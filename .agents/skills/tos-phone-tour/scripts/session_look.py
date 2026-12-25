"""Look at the saved files of a phone session (work order 139, issue #89): the lines that the operator typed by hand, as one tool. No adb, no input, no network. It only READS files; `note` writes one line.

  session_look.py rows A.raw B.raw                                          the rows that differ between two raw captures, and the rows of the app's bar
  session_look.py hp FRAME [FRAME ...]                                      the enemy HP bars, as the tools read them
  session_look.py marks FRAME [FRAME ...]                                   GO, END, the ring and the colour under GO
  session_look.py same-shots SESSION-FOLDER                                 equal pictures of a session of the app; it prints nothing when there are none
  session_look.py move RUN NAME                                             the three checks of one guarded move
  session_look.py note RUN STEP proven|not-proven|stop [FILE ...] [--start TIME]   the line of a step in RUN/SESSION.md

A value that no file gives is `?`, never a guess. Exit codes: 0 the answer; 1 the answer has something to write down or to stop for: read the line; 2 no answer, the reason is on stderr.
"""
import argparse
from collections import Counter, defaultdict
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
        go, end = marks.find_go(frame), marks.find_end(frame)
        if go:
            ring, why = marks.go_ring_colour(frame, *go)
            under, how = marks.go_colour(frame, go)
            print(f'{path} | GO {cell(go)} | END {cell(end)} | ring {ring or "?"} ({why}) | median {marks.base_colour(frame, *go, tag=True) or "?"} | under GO {under or "?"} ({how})')
        else:   # no cell to read: the typed line of the plan read the cell 0,0 all the same
            print(f'{path} | GO ? | END {cell(end)} | ring ? | median ? | under GO ? (no GO tag was found)')
    return 0


def same_shots(a):
    """The saved planning pictures of a session that are equal, and what the files cannot show: the service refuses a picture that it has seen, so an equal capture never comes into the folder. Only its
    line in bridge.jsonl says that it came."""
    sys.path.insert(0, str(HERE.parents[3] / 'bridge'))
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
        groups[sha256(shot.read_bytes()).hexdigest()].append(shot.name)
    for digest, names in groups.items():
        if len(names) > 1:
            once = came[digest[:16]] == 1
            print(' = '.join(names) + (': ONE picture came, and the service planned on it again (Re-plan, or the second search of `fast`). No fault' if once else ': bridge.jsonl does not say why'))
            faults += not once
    for places in repeated:
        print(' = '.join(f'{row.tag(n)} ({row.clock} {row.call}{f", refused {row.refused}" if row.refused else ""})' for row, n in places) + ': the phone sent ONE picture more than one time')
        faults += 1
    for name, number, why, text in session.unread:
        if name == 'bridge.jsonl':
            print(f'{name} line {number} cannot be read ({why}): the check is not complete')
            faults += 1
    return int(faults > 0)


# ---- move ----------------------------------------------------------------------------------------------------------------------------
def release_board(text):
    """The five rows of BOARD_AFTER_ROW in the log of a move (the board at the release, before the first runes dissolve), or None."""
    found = re.findall(r'^\[TOS\] BOARD_AFTER_ROW([0-4])=(.*)$', text, re.M)
    grid = [row.strip().split(',') for _, row in found]
    return grid if [n for n, _ in found] == list('01234') and all(len(row) == 6 for row in grid) else None


def left_by(grid):
    """The release board after its dissolves: three or more equal runes in a line go, the runes above them fall, and again. None = a rune that fell in new: nobody knows it before the move. New runes can
    also dissolve with old ones, so a move as planned can leave fewer of these runes at their places."""
    grid = [list(row) for row in grid]
    while True:
        gone = set()
        for y in range(5):
            for x in range(6):
                for line in ([(x, y), (x + 1, y), (x + 2, y)], [(x, y), (x, y + 1), (x, y + 2)]):
                    if line[2][0] < 6 and line[2][1] < 5 and grid[y][x] and all(grid[v][u] == grid[y][x] for u, v in line):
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
    left = [(x, y, rune) for y, row in enumerate(left_by(grid)) for x, rune in enumerate(row) if rune]
    seen = [marks.read_cell(frame, x, y)[0] for x, y, _ in left]
    there, unread = sum(a == rune for a, (_, _, rune) in zip(seen, left)), seen.count(None)
    return (f'{there} of the {len(left)} runes that the plan leaves lie at their places on {picture.name}' + (f', {unread} cannot be read' if unread else '')
            + '. All of them: a good sign, no proof. Fewer: no sign against the move, because new runes move the old ones')


def exit_check(code, audit, status, message):
    """(word, text): the exit code against what the logs say about the board. AUDIT: the lines of drag.py about this move. STATUS: the line that spin.sh wrote some seconds later ('' without one)."""
    seen, later = re.search(r'samples=(\d+) changed=(True|False)', audit), re.search(r'(?:^|\s)changed=(yes|no)(?:\s|$)', status)
    said = {}
    if seen and seen[1] != '0':
        said[f'drag.py on {seen[1]} pictures'] = 'yes' if seen[2] == 'True' else 'no'
    if later:
        said['STATUS'] = later[1]
    moved = next(iter(said.values())) if len(set(said.values())) == 1 else '?'
    text = f'exit={"?" if code is None else code}, the board changed: {moved}' + (f' ({", ".join(f"{who}: {what}" for who, what in said.items())})' if said else ' (no line says it)')
    if code in (4, 5):
        return 'STOP', f'{text}. {message}'
    if code == 0:
        ended = re.match(r'The move was played: .*?(?= Inspect the phone|$)', message)   # the wave or the battle ended before the board stood still
        return {'yes': 'ok', 'no': 'DIFFERS'}.get(moved, '?'), text + (f'. {ended[0]}' if ended else '')
    if code == 3 and moved == 'yes':
        return 'DIFFERS', text + '. The move can have landed (issue #66; on the free stage a long dissolve does this). Look at the phone. Never send it again'
    if code is None:
        text += f'. {message or "There is no exit line: the command still runs, or somebody ended it"}'
    return 'ok' if code == 3 and moved == 'no' else '?', text + '. Look at the phone. Never send it again'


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
    import replay_session
    run, log = a.run, a.run / 'actions.log'
    if not run.is_dir():
        raise Wrong(f'{run}: there is no such folder')
    for name, words in (('bridge.jsonl', 'a session of the app. Use `python bridge/session_report.py`'), ('turns.jsonl', 'a folder of turn.py. Its STATUS line and turns.jsonl have the numbers')):
        if (run / name).is_file():
            raise Wrong(f'{run}: {words}')
    if not log.is_file():
        raise Wrong(f'{log}: there is no such file')
    turns = replay_session.parse_actions(run)
    mine = [t for t in turns if t.name == a.name]
    if not mine:
        raise Wrong(f'{log}: it has no move `{a.name}`. ' + (f'The last moves in it: {", ".join(t.name for t in turns[-12:])}' if turns else 'It has no move at all'))
    turn = mine[-1]
    gate = turn.manual or turn.gate
    tool = 'drag.py' if turn.kind == 'drag' else f'drag.py by hand, after exit {turn.live_exit} of spin.sh' if turn.manual else 'spin.sh'
    others = [t.name for t in turns if t is not turn and t.name.partition('#')[0] == a.name.partition('#')[0]]
    head = f'MOVE {a.name} | {tool} | {turn.ts[:19]}' + (f' | also in this log: {", ".join(others)}' if others else '')
    ended = f'exit={"?" if turn.live_exit is None else turn.live_exit}'
    if gate and gate['started'] < turn.order:   # replay_session gives the gate of an older run to the newest run of its name: a dry run would hide a move that was sent
        raise Wrong(f'{log}: `{a.name}` ran more than one time, and {gate["id"]} is the gate of an older run. The newest run wrote over the log of that move: nobody can check it now. Give each move its own name')
    if turn.dry and not turn.manual:
        print(head, answer('exit', '-', f'{ended}: a dry run. No move was sent, there is nothing to check'), sep='\n')
        return 0
    if gate is None:
        refused = turn.live_exit == 1
        print(head, answer('exit', '-', f'{ended}: it stopped before the touch. No move was sent') if refused else answer('exit', '?', f'{ended}, and drag.py wrote no line. Look at the phone'), sep='\n')
        return int(not refused)
    code, message = gate.get('exit'), gate.get('message', '')
    if code == 1:
        print(head, answer('exit', '-', f'exit=1: no move was sent. {message}'), sep='\n')
        return 0
    plan = run / gate['plan']
    if not plan.is_file():
        raise Wrong(f'{plan}: the log of the move is not there. A plan from another folder: copy it into {run}, then run this again')
    text = plan.read_text(encoding='utf-8-sig', errors='replace')
    audit = '\n'.join(line for line in log.read_text(encoding='utf-8', errors='replace').split('\n') if f' | {gate["id"]} | ' in line)
    status = (turn.status or '') if not turn.manual else ''   # the STATUS line belongs to the move of spin.sh
    if turn.kind == 'spin' and not turn.manual and None not in (code, turn.live_exit) and code != turn.live_exit:
        code, message = None, f'drag.py says {code}, spin.sh says {turn.live_exit}'
    grid, found = release_board(text), [('exit', *exit_check(code, audit, status, message)), ('launched', *launch_check(audit)), ('combos', *combo_check(status, text))]
    if code in (0, 3):
        found.insert(1, ('as planned', '?', lying(text, (run / gate['id']).with_suffix('.post.raw'))))
    print(head, *(answer(*part) for part in found), sep='\n')
    print('BOARD_AFTER_ROW, the board at the release:' + (''.join(f'\n  {" ".join(f"{rune:<6}" for rune in row).rstrip()}' for row in grid) if grid else ' ?'))
    return int(found[0][1] == '?' or any(word in ('DIFFERS', 'STOP') for _, word, _ in found))   # `?` at `exit`: nobody knows if the move landed. The other checks are `?` on most moves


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


def evidence(run, name):
    """(path, the name in the line) of a file or a folder that shows the step: as typed, or from the run folder."""
    if re.search(r'[|\x00-\x1f]', name):
        raise Wrong(f'{name!r}: a name with a | or a control character cannot stand in the line')
    path = next((p for p in (Path(name), run / name) if p.exists()), None)
    if path is None:
        raise Wrong(f'{name}: there is no such file, here or in {run}. Nothing was written')
    inside = path.resolve().is_relative_to(run.resolve())
    return path, (path.resolve().relative_to(run.resolve()) if inside else Path(name)).as_posix()


def note(a, now=None):
    now = (now or datetime.now()).replace(microsecond=0)
    if not a.run.is_dir():
        raise Wrong(f'{a.run}: there is no such folder')
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,39}', a.step):
        raise Wrong(f'{a.step!r}: a step is 1 to 40 letters, digits, dots, underscores or hyphens, for example 2.4 or 2.22-wood')
    files = [evidence(a.run, name) for name in a.files]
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
    c = command('move', move, help='the three checks of one guarded move')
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
