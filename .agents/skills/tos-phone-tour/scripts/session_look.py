"""Look at the saved files of a phone session (work order 139, issue #89): the lines that the operator typed by hand, as one tool. No adb, no input, no network. It only READS files; `note` writes one line.

  session_look.py rows A.raw B.raw                                          the rows that differ between two raw captures, and the rows of the app's bar
  session_look.py hp FRAME [FRAME ...]                                      the enemy HP bars, as the tools read them
  session_look.py marks FRAME [FRAME ...]                                   GO, END, the ring and the colour under GO
  session_look.py same-shots SESSION-FOLDER                                 equal pictures of a session of the app; it prints nothing when there are none
  session_look.py move RUN NAME                                             the three checks of one guarded move: the newest run of this name
  session_look.py note RUN STEP proven|not-proven|stop [FILE ...] [--start TIME]   the line of a step in RUN/SESSION.md

A value that no file gives is `?`, never a guess. Exit codes: 0 the answer; 1 the answer has something to write down or to stop for: read the line; 2 no answer, the reason is on stderr.
"""
import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
from pathlib import Path
import re
import struct
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import helptext  # noqa: E402

PNG = b'\x89PNG\r\n\x1a\n'
LEVEL = 3                                          # a colour channel that differs by more than this is another pixel (the recorder changes a still pixel by 1 or 2)
BOARD_ROWS, BAR_ROWS = (620, 1069), (1072, 1169)   # of the 540x1170 frame: the app draws its path over the first ones and its bar over the second ones (`Place` in HiddenFrames.kt; android/README.md, step A1.6)
RUNES = {'Water', 'Fire', 'Wood', 'Light', 'Dark', 'Heart'}
RESULTS = {'proven': 'proven', 'not-proven': 'not proven', 'stop': 'stop'}
NOTE_LINE = re.compile(r'^- (?P<step>\S+) \| start .*? \| end (?P<end>\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) \| (?:proven|not proven|stop) \| ', re.M)


class Wrong(ValueError):
    """There is no answer: a file is missing, or it is not what the command needs."""


# ---- files -------------------------------------------------------------------------------------------------------------------------
def read(path):
    if path.is_dir():
        raise Wrong(f'{path}: a folder, not a file')
    try:
        return path.read_bytes()
    except OSError as error:
        raise Wrong(f'{path}: ' + ('there is no such file' if isinstance(error, FileNotFoundError) else f'the file cannot be read ({error.strerror or type(error).__name__})')) from error


def kind(data):
    """What the bytes of a file are, for the text of a refusal."""
    if data[:8] == PNG and len(data) > 33:
        return 'a PNG of {}x{}'.format(*struct.unpack('>II', data[16:24]))
    return 'a JPEG' if data[:3] == b'\xff\xd8\xff' else f'a file of {len(data):,} bytes'


def raw_capture(path):
    """The 540x1170 frame of a raw capture of the recorder. Only two of these can be compared row by row: a PNG of the whole screen that the PC makes smaller has other pixels everywhere."""
    import drag
    data = read(path)
    if len(data) != drag.RAW_BYTES or data[:8] == PNG:
        raise Wrong(f'{path}: {kind(data)}. `rows` needs a raw capture of the recorder: {drag.RAW_BYTES:,} bytes, 540x1170 RGB (`drag.py --capture-ref OUT.raw`, `*.ref.raw`, `drag-gate-*.raw`)')
    frame = drag.raw_frame(data)
    board = drag.board(frame)
    if not (board != board[0, 0]).any():
        raise Wrong(f'{path}: the place of the board has one flat colour: a black or an empty screen, no capture of the game')
    return frame


def capture(path):
    """The 540x1170 frame of a capture of the whole screen: raw bytes of the recorder, or a complete PNG of 1080x2340 (made smaller as every tool does it) or 540x1170."""
    import cv2
    import drag
    import enemy
    import numpy as np
    data = read(path)
    if data[:8] != PNG and len(data) == drag.RAW_BYTES:
        return drag.raw_frame(data)
    size = struct.unpack('>II', data[16:24]) if data[:8] == PNG and len(data) > 33 else None
    if size not in ((1080, 2340), (540, 1170)):
        raise Wrong(f'{path}: {kind(data)}. This is no capture of the whole screen: give a PNG of 1080x2340 or 540x1170, or a raw capture of {drag.RAW_BYTES:,} bytes')
    image = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR) if drag.complete_png(data) else None
    if image is None or image.shape != (size[1], size[0], 3):
        raise Wrong(f'{path}: the PNG is broken or not complete')
    return enemy.small_frame(image)


# ---- rows, hp, marks, same-shots -----------------------------------------------------------------------------------------------------
def rows(a):
    import numpy as np
    if a.first.exists() and a.second.exists() and a.first.samefile(a.second):
        raise Wrong(f'{a.first} and {a.second} are one file: give two captures')
    one, two = (raw_capture(path).astype(int) for path in (a.first, a.second))
    differ = np.flatnonzero((np.abs(one - two).max(axis=2) > LEVEL).any(axis=1))
    print(f'rows that differ: {len(differ)} first {differ[0] if len(differ) else "-"} last {differ[-1] if len(differ) else "-"}')
    found = False
    for name, (first, last), word in (('bar of the app', BAR_ROWS, 'STOP (step A1.6)'), ('board', BOARD_ROWS, 'LOOK: the path of the app, another board, or the sparks of GO and END')):
        here = differ[(differ >= first) & (differ <= last)]
        print(f'{name}, rows {first} to {last}: ' + (f'{len(here)} DIFFER, first {here[0]} last {here[-1]}. {word}' if len(here) else 'equal'))
        found |= len(here) > 0
    if not (one != two).any():
        print('NOTE the two files hold the same picture, pixel for pixel. Two captures of a running game are never that: is one file a copy of the other?')
        found = True
    if all((path.parent / 'bridge.jsonl').is_file() for path in (a.first, a.second)):
        print('NOTE both files are pictures of the app. A bar that is in both of them makes no difference: step A1.6 needs one capture of drag.py with the overlay closed')
        found = True
    return int(found)


def hp(a):
    import enemy
    for path, frame in [(path, capture(path)) for path in a.frames]:   # every file first: one wrong file gives no answer at all
        print(f'{path} | enemy_hp={enemy.hp_text(frame) or "?"}')
    return 0


def marks_of(a):
    import marks
    cell = lambda c: f'{c[0]},{c[1]}' if c else '?'   # noqa: E731
    for path, frame in [(path, capture(path)) for path in a.frames]:
        go = marks.find_go(frame)
        if not go:   # marks.py looks for END only after it found a GO tag: red lines of runes, cards and menus can look like the sparks of END. The typed line of the plan always looked, and read the cell 0,0
            print(f'{path} | GO ? | END ? | ring ? | median ? | under GO ? (no GO tag was found)')
            continue
        end, (ring, why), (under, how) = marks.find_end(frame), marks.go_ring_colour(frame, *go), marks.go_colour(frame, go)
        print(f'{path} | GO {cell(go)} | END {cell(end)} | ring {ring or "?"} ({why}) | median {marks.base_colour(frame, *go, tag=True) or "?"} | under GO {under or "?"} ({how})')
    return 0


def same_shots(a):
    """The saved planning pictures of a session that are equal, and what the files cannot show: the service refuses a capture that comes again, so it never comes into the folder. Only its line in bridge.jsonl says
    that it came. Equal pictures with newer time stamps are no fault: a screen on which nothing moves (work order 176). A file that is no whole picture, or that bridge.jsonl does not have, is different from every
    other one and proves nothing: no answer."""
    sys.path.insert(0, str(HERE.parents[3] / 'bridge'))
    import drag
    import session_report
    try:
        session = session_report.Session(a.folder)
    except session_report.NoSession as error:
        raise Wrong(str(error)) from error
    shots, repeated = sorted(a.folder.glob('t*.ref.raw')), session.repeated()
    if len(shots) < 2 and not repeated:   # a phone that sends one picture again and again leaves ONE saved picture
        raise Wrong(f'{a.folder}: it has {len(shots)} saved pictures `tNNN.ref.raw`: there is nothing to compare')
    came, groups, faults = Counter(entry.get('sha256') for row in session.rows for entry in row.frames), defaultdict(list), 0
    for shot in shots:
        data = shot.read_bytes()
        digest = sha256(data).hexdigest()
        why = (f'{kind(data)}, no whole picture ({drag.RAW_BYTES:,} bytes)' if len(data) != drag.RAW_BYTES else
               'bridge.jsonl has no picture with these bytes' + (f' ({len(session.unread)} lines of the two files cannot be read)' if session.unread else '') if digest[:16] not in came else '')
        if why:
            raise Wrong(f'{shot}: {why}. The saved pictures cannot be compared' + (f'. And {len(repeated)} pictures came more than one time: see `python bridge/session_report.py`' if repeated else ''))
        groups[digest].append(shot.name)
    again = {row.frames[n]['sha256'] for places in repeated for row, n in places}
    for digest, names in groups.items():
        if len(names) > 1:
            times = came[digest[:16]]
            print(' = '.join(names) + (': ONE picture came, and the service planned on it again (Re-plan, or the second search of `fast`). No fault' if times == 1 else f': bridge.jsonl has this picture {times} times'
                                       + ('' if digest[:16] in again else ', each time with a newer time stamp: a screen on which nothing moved. No fault')))
            faults += digest[:16] in again
    for places in repeated:
        print(' = '.join(f'{row.tag(n)} ({row.clock} {row.call}{f", refused {row.refused}" if row.refused else ""})' for row, n in places) + ': the phone sent ONE picture more than one time')
        faults += 1
    for name, number, why, text in session.unread:
        if name == 'bridge.jsonl':
            print(f'{name} line {number} cannot be read ({why}): the check is not complete')
            faults += 1
    return int(faults > 0)


# ---- move ----------------------------------------------------------------------------------------------------------------------------
@dataclass
class Run:
    """One try of a move: a `guarded spin` of spin.sh, or a guarded drag of drag.py that no spin.sh made (a person sent the plan)."""
    time: str
    tool: str
    plan: str
    dry: bool = False
    exit: int = None      # of spin.sh
    status: str = ''      # the STATUS line that spin.sh wrote some seconds after its move
    gate: str = None      # the gate capture of drag.py: the touch was near. The fields below come from its lines
    route: tuple = None   # the first cell and the number of moves of the path that drag.py got
    audit: str = ''
    code: int = None      # of drag.py
    message: str = ''


def runs_in(log):
    """{name in small letters: [Run, ...]} of an actions.log: the oldest run of a name first, and the name with the newest run last. replay_session.parse_actions cannot give this. It keeps one gate and one
    typed drag for each name of spin.sh, so a run can be missing there. A line that could hide a newer run is no answer. Small letters: `m1.log` and `M1.log` are one file on Windows."""
    text, names, spins, gates = log.read_text(encoding='utf-8', errors='replace'), {}, {}, {}
    if text and not text.endswith('\n'):
        raise Wrong(f'{log}: the last line is cut (it has no line feed). It can be a newer run of this move')

    def add(name, run):
        names[name.casefold()] = [*names.pop(name.casefold(), []), run]
        return run
    for number, line in enumerate(text.split('\n'), 1):
        time, who, said = (line.split(' | ', 2) + ['', ''])[:3]
        if who.startswith('drag-gate-'):
            if who not in gates:
                start = re.match(r'(.+?) \| (.+?) \| .*\bguard one drag from \((\d), (\d)\), (\d+) moves', said)
                if not start:
                    raise Wrong(f'{log} line {number}: the first line of {who} cannot be read. It can be a newer run of this move')
                name = Path(start[2]).stem
                own = spins.get(name)   # a spin.sh that still runs: this is its drag. Else a person sent the plan
                if not (own and own.exit is None and own.gate is None and not own.dry and (start[1], start[2]) == (f'{name}.ref.raw', own.plan)):
                    own = add(name, Run(time[:19], 'drag.py', start[2]))
                own.gate, own.route, gates[who] = who, (f'{start[3]},{start[4]}', int(start[5])), own
            run, ended = gates[who], re.match(r'exit=(\d+) \| (.*)', said)
            run.audit += said + '\n'
            if ended:
                run.code, run.message = int(ended[1]), ended[2]
        elif begin := re.match(r'guarded spin (?!exit \d)(.*) \| \S+\.log$', said):
            spins[who] = add(who, Run(time[:19], 'spin.sh', f'{who}.log', '--dry' in begin[1].split()))
        elif who in spins and (ended := re.match(r'guarded spin exit (\d+)', said)):
            spins[who].exit = int(ended[1])
        elif who in spins and said.startswith('STATUS'):
            spins[who].status = said
    return names


def touched(run):
    """Did this run touch the board: 'yes' (drag.py tried the touch-down: its exit codes 0, 3, 4 and 5), 'no' (a dry run, or it stopped before the touch), or '?' (nobody knows)."""
    if run.gate is None:   # drag.py writes its first line before it sends anything
        return 'no' if run.dry or run.exit == 1 else '?'
    return 'yes' if run.code in (0, 3, 4, 5) else 'no' if run.code == 1 and run.exit in (None, 1) else '?'


def sent_plan(folder, run):
    """The text of the plan that this run sent. drag.py writes the first cell and the number of moves of the path into actions.log: a plan that somebody made later under the same name has others
    (gods-night/b, w4h: three plans with one name)."""
    path = folder / run.plan
    if not path.is_file():
        raise Wrong(f'{path}: the log of the move is not there. A plan from another folder: copy it into {folder}, then run this again')
    text = path.read_text(encoding='utf-8-sig', errors='replace')
    paths = re.findall(r'\bpath=([^\r\n]*)', text, re.I)   # as drag.route reads it: exactly one
    cells = paths[0].split() if len(paths) == 1 else []
    if (cells[:1], len(cells) - 1) != ([run.route[0]], run.route[1]):
        now = f'a path from {cells[0]} with {len(cells) - 1} moves' if cells else 'not one path'
        raise Wrong(f'{path}: this is not the plan that was sent. actions.log says from {run.route[0]} with {run.route[1]} moves, and the file has {now}. Nobody can check the move with it')
    return text


def release_board(text):
    """The five rows of BOARD_AFTER_ROW in the log of a move (the board at the release, before the first runes dissolve), or None."""
    found = re.findall(r'^\[TOS\] BOARD_AFTER_ROW([0-4])=(.*)$', text, re.M)
    grid = [row.strip().split(',') for _, row in found]
    return grid if [n for n, _ in found] == list('01234') and all(len(row) == 6 for row in grid) else None


def left_by(grid, twos=(), when='all'):
    """The release board after its dissolves: three or more equal runes in a line go (two or more of a rune of TWOS in the batches of WHEN, work order 168), the runes above them fall, and again. None = a rune that fell in new: nobody knows it before the move. New runes can
    also dissolve with old ones, so a move as planned can leave fewer of these runes at their places."""
    grid, batch = [list(row) for row in grid], 0
    while True:
        gone, batch = set(), batch + 1
        here = twos if when == 'all' or (when == 'first') == (batch == 1) else ()
        for y in range(5):
            for x in range(6):
                n = 2 if grid[y][x] in here else 3
                for line in ([(x + i, y) for i in range(n)], [(x, y + i) for i in range(n)]):
                    if line[-1][0] < 6 and line[-1][1] < 5 and grid[y][x] and all(grid[v][u] == grid[y][x] for u, v in line):
                        gone.update(line)
        if not gone:
            return grid
        for x in range(6):
            stay = [grid[y][x] for y in range(5) if (x, y) not in gone]
            for y, rune in enumerate([None] * (5 - len(stay)) + stay):
                grid[y][x] = rune


def lying(text, picture):
    """How many of the runes that the plan leaves on the board lie at their places on PICTURE, the last capture of drag.py after the move; or the words why nobody can count them."""
    import drag
    import marks
    grid = release_board(text)
    if grid is None:
        return 'the log of the move has no BOARD_AFTER_ROW'
    if {rune for row in grid for rune in row} - RUNES or re.search(r'^\[TOS\] NO_SOLVABLE=', text, re.M):
        return 'the board has marked runes, and the count is for plain runes only'
    if not picture.is_file():
        return f'{picture.name} is not there'
    data = picture.read_bytes()
    if len(data) != drag.RAW_BYTES:
        return f'{picture.name} is no raw capture ({kind(data)})'
    frame = drag.raw_frame(data)
    twos, when = (re.search(rf'^\[TOS\] {name}=([A-Za-z,]+)', text, re.M) for name in ('TWO_MATCH', 'TWO_MATCH_WHEN'))
    left = [(x, y, rune) for y, row in enumerate(left_by(grid, twos[1].split(',') if twos else (), when[1] if when else 'all')) for x, rune in enumerate(row) if rune]
    seen = [marks.read_cell(frame, x, y)[0] for x, y, _ in left]
    there, unread = sum(a == rune for a, (_, _, rune) in zip(seen, left)), seen.count(None)
    return (f'{there} of the {len(left)} runes that the plan leaves lie at their places on {picture.name}' + (f', {unread} cannot be read' if unread else '')
            + '. All of them: a good sign, no proof. Fewer: no sign against the move, because new runes move the old ones')


def board_says(run):
    """('yes', 'no' or '?', text): what the logs say about the board after a move: the pictures of drag.py, and STATUS of spin.sh some seconds later."""
    seen, later = re.search(r'samples=(\d+) changed=(True|False)', run.audit), re.search(r'(?:^|\s)changed=(yes|no)(?:\s|$)', run.status)
    said = {}
    if seen and seen[1] != '0':
        said[f'drag.py on {seen[1]} pictures'] = 'yes' if seen[2] == 'True' else 'no'
    if later:
        said['STATUS'] = later[1]
    moved = next(iter(said.values())) if len(set(said.values())) == 1 else '?'
    return moved, f'the board changed: {moved}' + (f' ({", ".join(f"{who}: {what}" for who, what in said.items())})' if said else ' (no line says it)')


def told(run):
    """One line for a run, from actions.log only."""
    ended = run.exit if run.gate is None else run.code
    text = f'exit={"?" if ended is None else ended}'
    if touched(run) == 'no':
        return f'{text}, a dry run' if run.dry else f'{text}, it stopped before the touch'
    if run.gate is None:
        return f'{text}, and drag.py wrote no line'
    launch = re.search(r'launched=\d+/\d+ still_charged=\[[^\]]*\]', run.audit)
    return f'{text}, {board_says(run)[1]}' + (f', {launch[0]}' if launch else '')


def exit_check(run):
    """(word, text): the exit code of a move against what the logs say about the board."""
    code, message, look = run.code, run.message, '. Look at the phone. Never send it again'
    if None not in (code, run.exit) and code != run.exit:
        code, message = None, f'drag.py says {run.code}, spin.sh says {run.exit}'
    moved, says = board_says(run)
    text = f'exit={"?" if code is None else code}, {says}'
    if code in (4, 5):
        return 'STOP', f'{text}. {message}'
    if code == 0:
        ended = re.match(r'The move was played: .*?(?= Inspect the phone|$)', message)   # the wave or the battle ended before the board stood still
        return {'yes': 'ok', 'no': 'DIFFERS'}.get(moved, '?'), text + (f'. {ended[0]}' if ended else '')
    if code == 3 and moved == 'yes':
        return 'DIFFERS', f'{text}. The move can have landed (issue #66; on the free stage a long dissolve does this){look}'
    if code == 3:
        return '?', f'{text}. A touch-down was tried, and nobody knows what it did{look}'
    return '?', f'{text}. {message or "There is no exit line: the command still runs, or somebody ended it"}{look}'


def launch_check(audit):
    """`launched=n/m` of the portraits against the banner of the game, which no file has."""
    seen = re.search(r'launched=(\d+)/(\d+) still_charged=\[([^\]]*)\](?: charged_now=\[[^\]]*\])?(?: unknown=\[([^\]]*)\])?', audit)
    taps = re.search(r'\| taps=(\d+)/(\d+) ', audit)
    if seen:
        n, planned = int(seen[1]), int(seen[2])
        banner = f'the banner must show {n} x 100兆 = {n * 100}兆' if n else 'the banner must show no launch'
        if seen[4]:   # drag.py does not count a slot whose portrait it cannot read: one launch more is possible
            return '?', f'launched={n}/{planned}, and the portrait of slot {seen[4]} cannot be read. banner=?: count it on the screen, n x 100兆'
        return '?' if n == planned else 'DIFFERS', f'launched={n}/{planned}' + (f', still charged: slot {seen[3]}' if seen[3] else '') + f'. banner=?: {banner}, read it on the screen'
    if taps:
        return '?', f'launched=?/{taps[2]} ({taps[1]} taps were sent). banner=?: count it on the screen, n x 100兆'
    return '-', 'no launch tap in this move'


def combo_check(status, text):
    """`combos_seen` (STATUS) against `combos_planned` (the log of the move, and STATUS)."""
    import status as status_line
    seen = re.search(r'(?:^|\s)combos_seen=(\d+)(?:\s|$)', status)
    planned = {found for found in (status_line.planned_combos(text), *re.findall(r'(?:^|\s)combos_planned=(\d+)(?:\s|$)', status)) if found}
    plan = planned.pop() if len(planned) == 1 else None
    words = f'combos_seen={seen[1] if seen else "?"} combos_planned={plan or "?"}'
    if not seen or not plan:
        return '?', words + ': not read' + (f' (the log of the move and STATUS name two numbers: {", ".join(sorted(planned))})' if planned else '')
    more = int(seen[1]) - int(plan)
    why = '' if not more else ': more, new runes that fall in add combos' if more > 0 else ': fewer. The number is a lower bound (a late picture misses the last ones): count it in the video'
    return ('DIFFERS' if more else 'ok'), words + why


def answer(name, word, words):
    return f'{name:<10} {word:<8} {words}'


def move(a):
    """The answer for the newest run of a name. A line for each older run comes first: `No move was sent` is said only when no run of the name touched the board (review 139, H1: a plan that was refused and
    then sent had the answer of its first run)."""
    folder, log = a.run, a.run / 'actions.log'
    if not folder.is_dir():
        raise Wrong(f'{folder}: there is no such folder')
    for name, words in (('bridge.jsonl', 'a session of the app. Use `python bridge/session_report.py`'), ('turns.jsonl', 'a folder of turn.py. Its STATUS line and turns.jsonl have the numbers')):
        if (folder / name).is_file():
            raise Wrong(f'{folder}: {words}')
    if not log.is_file():
        raise Wrong(f'{log}: there is no such file')
    names, asked = runs_in(log), a.name.casefold()
    key, _, number = (asked, '', '') if asked in names else asked.partition('#')
    if key not in names:
        last = [Path(runs[-1].plan).stem for runs in names.values()][-12:]
        raise Wrong(f'{log}: it has no move `{a.name}`. ' + (f'The last moves in it: {", ".join(last)}' if last else 'It has no move at all'))
    runs = names[key]
    newest, of = runs[-1], len(runs)
    name = Path(newest.plan).stem
    if number not in ('', str(of)):
        raise Wrong(f'{log}: the newest run of `{name}` is run {of}. `move` answers for the newest run only, not for run {number}')
    found = [(f'run {n} of {of}', dict(yes='SENT', no='-').get(touched(run), '?'), f'{run.tool} {run.plan} | {run.time} | {told(run)}') for n, run in enumerate(runs[:-1], 1)]
    others = [f'{part} ' + ('WAS SENT' if word == 'SENT' else 'can have been sent') for part, word, _ in found if word != '-']
    text = None
    if touched(newest) == 'no':
        none = 'No move was sent' + (f', in none of the {of} runs of this name' if of > 1 else '')
        found.append(('exit', '-', f'{told(newest)}. ' + (f'This run sent nothing, but {" and ".join(others)}' if others else none) + (f'. {newest.message}' if newest.message else '')))
    elif newest.gate is None:
        found.append(('exit', '?', f'{told(newest)}. Look at the phone'))
    else:
        text = sent_plan(folder, newest)
        found.append(('exit', *exit_check(newest)))
        if newest.code in (0, 3):
            found.append(('as planned', '?', lying(text, (folder / newest.gate).with_suffix('.post.raw'))))
        found += [('launched', *launch_check(newest.audit)), ('combos', *combo_check(newest.status, text))]
    print(f'MOVE {name}, run {of} of {of} | {newest.tool} {newest.plan} | {newest.time}', *(answer(*part) for part in found), sep='\n')
    if text is not None:
        grid = release_board(text)
        print('BOARD_AFTER_ROW, the board at the release:' + (''.join(f'\n  {" ".join(f"{rune:<6}" for rune in row).rstrip()}' for row in grid) if grid else ' ?'))
    left = [f'{part} {word}' for part, word, _ in found if word not in ('ok', '-')]
    if left:
        print(f'NOT A PASS: {", ".join(left)}. Look at the screen')
    return int(any(word in ('SENT', 'DIFFERS', 'STOP') or word == '?' and part not in ('as planned', 'launched', 'combos') for part, word, _ in found))   # these three are `?` on most moves


# ---- note ----------------------------------------------------------------------------------------------------------------------------
def typed_start(text, now):
    for form in ('%H:%M', '%H:%M:%S'):
        try:
            return datetime.combine(now.date(), datetime.strptime(text, form).time())
        except ValueError:
            pass
    try:
        start = datetime.fromisoformat(text)
    except ValueError:
        start = None
    if start is None or start.tzinfo:
        raise Wrong(f'--start {text}: give HH:MM or HH:MM:SS of today, or "YYYY-MM-DD HH:MM"')
    return start


def evidence(run, name, proof):
    """(path, the name in the line) of a file or a folder that shows the step: as typed, or from the run folder. PROOF: for `proven` a folder must name the step and hold a file."""
    if not name.strip():
        raise Wrong('an empty name shows nothing (a shell variable that is not set?). Nothing was written')
    if re.search(r'[|\x00-\x1f]', name):
        raise Wrong(f'{name!r}: a name with a | or a control character cannot stand in the line')
    path = next((p for p in (Path(name), run / name) if p.exists()), None)
    if path is None:
        raise Wrong(f'{name}: there is no such file, here or in {run}. Nothing was written')
    if proof and path.is_dir():
        if run.resolve().is_relative_to(path.resolve()):
            raise Wrong(f'{name}: this folder holds the whole run, so it shows no step. Name the files of the step. Nothing was written')
        if not any(p.is_file() for p in path.rglob('*')):
            raise Wrong(f'{name}: this folder has no file, so it shows nothing. Nothing was written')
    inside = path.resolve().is_relative_to(run.resolve())
    return path, (path.resolve().relative_to(run.resolve()) if inside else Path(name)).as_posix()


def note(a, now=None):
    now = (now or datetime.now()).replace(microsecond=0)
    if not a.run.is_dir():
        raise Wrong(f'{a.run}: there is no such folder')
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,39}', a.step):
        raise Wrong(f'{a.step!r}: a step is 1 to 40 letters, digits, dots, underscores or hyphens, for example 2.4 or 2.22-wood')
    files = [evidence(a.run, name, a.result == 'proven') for name in a.files]
    if a.result == 'proven' and not files:
        raise Wrong('`proven` needs the files that show it. Nothing was written')
    page = a.run / 'SESSION.md'
    old = read(page) if page.exists() else b''
    if old[:2] in (b'\xff\xfe', b'\xfe\xff'):
        raise Wrong(f'{page}: it is UTF-16 text. Save it as UTF-8. Nothing was written')
    before = [m for m in NOTE_LINE.finditer(old.decode('utf-8', 'replace').replace('\r\n', '\n')) if m['end'][:10] == f'{now:%Y-%m-%d}']
    first = min((datetime.fromtimestamp(int(path.stat().st_mtime)) for path, _ in files), default=None)
    if a.start:
        start, source = typed_start(a.start, now), ''
        if start > now:
            raise Wrong(f'--start {a.start}: this is after the end of the step ({now:%H:%M:%S}). Nothing was written')
    elif before:   # the steps follow each other
        start, source = datetime.fromisoformat(before[-1]['end']), f' (end of {before[-1]["step"]})'
    elif first and first <= now:
        start, source = first, ' (time of the first file)'
    else:
        start, source = None, ''
    line = f'- {a.step} | start {f"{start:%Y-%m-%d %H:%M:%S}" if start else "?"}{source} | end {now:%Y-%m-%d %H:%M:%S} | {RESULTS[a.result]} | {", ".join(name for _, name in files) or "-"}'
    with page.open('ab') as out:
        out.write((b'' if not old or old.endswith(b'\n') else b'\n') + line.encode('utf-8') + b'\n')
    print(f'{page}: {line}')
    return 0


def main(argv=None):
    helptext.utf8_streams()
    p = argparse.ArgumentParser(description=__doc__, epilog=helptext.text('session_look'), formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    sub = p.add_subparsers(dest='command', required=True, metavar='COMMAND')

    def command(name, run, **what):
        c = sub.add_parser(name, allow_abbrev=False, **what)
        c.set_defaults(run_command=run)
        return c
    c = command('rows', rows, help='the rows that differ between two raw captures')
    c.add_argument('first', type=Path, metavar='A.raw')
    c.add_argument('second', type=Path, metavar='B.raw')
    for name, run, text in (('hp', hp, 'the enemy HP bars of a capture'), ('marks', marks_of, 'GO, END and the colour under GO of a capture')):
        command(name, run, help=text).add_argument('frames', type=Path, nargs='+', metavar='FRAME')
    command('same-shots', same_shots, help='equal pictures of a session of the app').add_argument('folder', type=Path, metavar='SESSION-FOLDER')
    c = command('move', move, help='the three checks of one guarded move: the newest run of this name')
    c.add_argument('run', type=Path, metavar='RUN')
    c.add_argument('name', metavar='NAME')
    c = command('note', note, help='one line for a step in RUN/SESSION.md')
    c.add_argument('run', type=Path, metavar='RUN')
    c.add_argument('step', metavar='STEP')
    c.add_argument('result', choices=list(RESULTS))
    c.add_argument('files', nargs='*', metavar='FILE')
    c.add_argument('--start', metavar='TIME', help='when the step began: HH:MM of today. Without it: the end of the line before, else the time of the first file')
    a = p.parse_args(argv)
    try:
        return a.run_command(a)
    except Wrong as error:
        print(f'session_look {a.command}: {error}', file=sys.stderr)
        return 2
    except Exception as error:   # a fault of this tool is no answer: the exit code 1 of Python would say that something differs
        print(f'session_look {a.command}: fault: {type(error).__name__}: {error}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
