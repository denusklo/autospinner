"""Work order 131 (issue #5): every recorded move of the forced team P2 (公主 ‧ 夜刀神十香 as leader) against the model of the touch conversion. No phone, no adb, no touch.

Usage: replay131.py [--part convert|shape|both] [--models] [--corners] [--write-fixture] [--json FILE]     (run it with the repository .venv Python; a builder worktree reads the recordings of the main folder)

PART shape (issue #4): the one recorded board with a shape plate AND the GO and END marks (sat-1212/relic/360-3.png): the colours by the real reader, the two marks by the marks
reader of the tools (marks.py), the outline by the outline reader, then the plan of `autospin.js --puzzle auto --puzzle-image ... --board ... --start GO --end END`.

PART convert (issue #5):

What it does, for each of the nine recorded moves of the two P2 stages (preset-run/s2: t1, c1, c2, c3, h1; sun-play: a1, c1, c2, c3; the moves are named in the actions.log of
the folder, a drag.py run with NAME.ref.raw and the plan NAME.txt or NAME.log):
  1. the board BEFORE: the planning capture NAME.ref.raw through the REAL reader (`node phone/autospin.js --turn-frame --dry --inspect-cells --cell-rgb`): the colour of every
     cell and the eye-badge cells (BADGE_CELLS, kind race_badge); a cell that the one-frame reader calls `Water^` is judged by the tools' own rule for an enhanced rune
     (phone/tools/enhanced.py: colour signature and the cell classifier);
  2. the ROUTE: the PATH line of the plan that drag.py sent;
  3. the board AFTER: the first capture after the move that shows a settled board (no run of three), read the same way. The game shows the board only after the runes
     dissolved and new runes fell in, so the comparison is: the model plays the route, its runes dissolve and fall, and the settled board must be equal in all 30 cells
     (colour and look). The runes that fall in are not known: one that is still on the board is read from it; ones that fell in and dissolved are searched (the fewest).
  4. for h1 (the wave ended: no settled board) the screen recording h1.mp4: the reader on single frames during the drag (the runes turn while the finger moves).
The model is phone/convert-start.js (`replayRecorded`); `--models` prints every other reading of the rule too; `--corners` asks, for a move that the rule does not reproduce,
whether it does when the finger did not touch ONE cell of the route. `--write-fixture` writes phone/fixtures/convert-start/recorded.json (the typed boards: letters and looks, no
picture); without it the boards that are read now are compared with that file, cell by cell.
Exit code 0: the fixture equals the recordings and every move gives the result that the fixture expects. 1: a difference. 3: the recordings are not on this machine.
"""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess as sp
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / 'phone' / 'tools'))
FIXTURE = ROOT / 'phone' / 'fixtures' / 'convert-start' / 'recorded.json'
LETTER = dict(Water='w', Fire='f', Wood='g', Light='l', Dark='d', Heart='h')

# (name, folder, planning capture, plan, capture of the settled board, the next planning capture (a second witness of the same board) or None, link, drag exit code)
MOVES = [
    ('preset-run/s2/t1', 'preset-run/s2', 't1.ref.raw', 't1.log', 't1.png', 'c1.ref.raw', 'usb', 0),
    ('preset-run/s2/c1', 'preset-run/s2', 'c1.ref.raw', 'c1.txt', 'c1-after.png', 'c2.ref.raw', 'usb', 0),
    ('preset-run/s2/c2', 'preset-run/s2', 'c2.ref.raw', 'c2.txt', 'c2-after.png', 'c3.ref.raw', 'usb', 0),
    ('preset-run/s2/c3', 'preset-run/s2', 'c3.ref.raw', 'c3.txt', 'c3-after.png', None, 'usb', 0),
    ('preset-run/s2/h1', 'preset-run/s2', 'h1.ref.raw', 'h1.txt', None, None, 'usb', 0),
    ('sun-play/a1', 'sun-play', 'a1.ref.raw', 'a1.log', 'a2.ref.raw', 'c1.ref.raw', 'wifi', 3),
    ('sun-play/c1', 'sun-play', 'c1.ref.raw', 'c1.txt', 'c1-after.png', 'c2.ref.raw', 'wifi', 3),
    ('sun-play/c2', 'sun-play', 'c2.ref.raw', 'c2.txt', 'c2-after.png', 'c3.ref.raw', 'wifi', 3),
    ('sun-play/c3', 'sun-play', 'c3.ref.raw', 'c3.txt', None, None, 'wifi', 3),
]
NO_AFTER = {'preset-run/s2/h1': 'the move ended the wave (VICTORY): no settled board; the screen recording h1.mp4 shows the drag',
            'sun-play/c3': 'the move ended the stage: the capture after it shows no board'}
VIDEO = ('preset-run/s2/h1', 'h1.mp4', [186, 194, 197, 200, 203, 206, 207])   # frames of the drag of h1 (42 frames per second; the finger goes down near frame 188, the runes dissolve from frame 208)


def shots():
    env = os.environ.get('TOS_SHOTS')
    candidates = [Path(env)] if env else []
    candidates.append(ROOT / 'phone' / 'screenshots')
    done = sp.run(['git', '-C', str(ROOT), 'rev-parse', '--path-format=absolute', '--git-common-dir'], capture_output=True, text=True)
    if done.returncode == 0:
        main = Path(done.stdout.strip()).parent
        candidates.append(main / 'phone' / 'screenshots')
        os.environ.setdefault('TOS_CELLS_DATA', str(main / 'phone' / 'datasets' / 'cells'))
    return next((c for c in candidates if (c / 'preset-run' / 's2' / 'h1.ref.raw').is_file() and (c / 'sun-play' / 'a1.ref.raw').is_file()), None)


def frame_of(path):
    import cv2
    import numpy as np
    if path.suffix == '.raw':
        return cv2.cvtColor(np.frombuffer(path.read_bytes(), np.uint8).reshape(1170, 540, 3), cv2.COLOR_RGB2BGR)
    image = cv2.imread(str(path))
    if image is None or image.shape[:2] != (2340, 1080):
        raise ValueError(f'{path.name}: not a 1080x2340 capture')
    return cv2.resize(image, (540, 1170), interpolation=cv2.INTER_AREA)


def read_tokens(frame):
    """The 30 tokens of a 540x1170 frame by the real reader: `d` plain, `d*` eye badge, `de` enhanced without a badge, `?LABEL` a cell that is not a plain read."""
    import cv2
    import badge_kind
    import enhanced
    full = cv2.resize(frame, (1080, 2340), interpolation=cv2.INTER_NEAREST)
    done = sp.run(['node', str(ROOT / 'phone' / 'autospin.js'), '--turn-frame', '--dry', '--inspect-cells', '--cell-rgb'], input=cv2.cvtColor(full, cv2.COLOR_BGR2RGBA).tobytes(),
                  stdout=sp.PIPE, stderr=sp.STDOUT, cwd=ROOT, timeout=180)
    text = done.stdout.decode('utf-8', 'replace')
    labels = None
    for pattern in ('CELL_RGB=', 'ORDINARY_CELLS='):
        if pattern in text:
            labels = [e.split(':')[0] for e in text.split(pattern)[1].split()[0].split(',')]
            break
    if labels is None or len(labels) != 30:
        raise ValueError('the reader printed no cell labels: ' + text[-300:])
    badges = badge_kind.parse(text).accepted
    glow = [(i % 6, i // 6) for i, label in enumerate(labels) if label == 'Water^']
    judged = enhanced.resolve(full, glow) if glow else {}
    tokens = []
    for i, label in enumerate(labels):
        cell = (i % 6, i // 6)
        if cell in badges and label in LETTER:
            tokens.append(LETTER[label] + '*')
        elif label in LETTER:
            tokens.append(LETTER[label])
        elif cell in judged:
            tokens.append(judged[cell]['letter'] + 'e')
        else:
            tokens.append('?' + label)
    return tokens


def rows_of(tokens):
    return [' '.join(tokens[y * 6:y * 6 + 6]) for y in range(5)]


def path_of(file):
    text = file.read_text(encoding='utf-8', errors='replace')
    found = re.search(r'PATH=([0-9, ]+)', text) or re.search(r'^path=([0-9, ]+)', text, re.M)
    return ' '.join(found.group(1).split())


def has_run(tokens):
    t = [k[0] for k in tokens]
    return any(t[y * 6 + x] == t[y * 6 + x + 1] == t[y * 6 + x + 2] for y in range(5) for x in range(4)) or any(t[y * 6 + x] == t[y * 6 + 6 + x] == t[y * 6 + 12 + x] for x in range(6) for y in range(3))


def video_states(root):
    """The reader on single frames of h1.mp4: for every cell of the route its token on that frame (`?` when the finger or a moving rune covers it)."""
    import cv2
    name, file, wanted = VIDEO
    folder = root / [m for m in MOVES if m[0] == name][0][1]
    route = path_of(folder / [m for m in MOVES if m[0] == name][0][3]).split()
    capture = cv2.VideoCapture(str(folder / file))
    states, index = [], 0
    while True:
        ok, frame = capture.read()
        if not ok or index > max(wanted):
            break
        if index in wanted:
            if frame.shape[:2] != (1170, 540):
                raise ValueError(f'{file}: frame size {frame.shape[:2]}')
            tokens = read_tokens(frame)
            states.append(dict(frame=index, route=' '.join((tokens[int(c[2]) * 6 + int(c[0])] if not tokens[int(c[2]) * 6 + int(c[0])].startswith('?') else '?') for c in route)))
        index += 1
    capture.release()
    return states


def read_moves(root, out=print):
    moves = []
    for name, folder, before, plan, after, witness, link, code in MOVES:
        base = root / folder
        entry = dict(name=name, link=link, drag_exit=code, before=rows_of(read_tokens(frame_of(base / before))), path=path_of(base / plan),
                     sources=dict(before=f'{folder}/{before}', plan=f'{folder}/{plan}', after=f'{folder}/{after}' if after else None))
        bad = [t for row in entry['before'] for t in row.split() if t.startswith('?')]
        if bad:
            raise ValueError(f'{name}: the board before has cells that are not read: {bad}')
        if after:
            tokens = read_tokens(frame_of(base / after))
            if any(t.startswith('?') for t in tokens) or has_run(tokens):
                raise ValueError(f'{name}: {after} does not show a settled, readable board')
            entry['after'] = rows_of(tokens)
            if witness:
                entry['after_equals_next_planning_capture'] = rows_of(read_tokens(frame_of(base / witness))) == entry['after']
        else:
            entry['after'] = None
            entry['why_no_after'] = NO_AFTER[name]
        moves.append(entry)
        out(f'read {name}: start {entry["path"].split()[0]}, {len(entry["path"].split()) - 1} moves' + ('' if after else ' (no settled board)'))
    return moves


def node_replay(moves, extra=()):
    """The table lines of phone/convert-start.js for MOVES (a list of fixture entries; given on stdin, no file is written)."""
    done = sp.run(['node', str(ROOT / 'phone' / 'convert-start.js'), '--replay-recorded', '-', *extra], input=json.dumps(dict(moves=moves)), capture_output=True, text=True, cwd=ROOT, timeout=900)
    return done.returncode, [line for line in done.stdout.splitlines() if line.startswith('CONVERT_REPLAY')]


def corner_question(move):
    """For a move that the rule does not reproduce: the moves N for which it does when the cell of move N is not touched (0 or 1 runes that fell in and dissolved)."""
    code = ("const C=require('./phone/convert-start.js');const m=JSON.parse(require('fs').readFileSync(0,'utf8'));const n=m.path.split(' ').length;const hit=[];"
            "for(let i=1;i<n-1;i++){const r=C.replayRecorded(m,'rule',1,i);if(r.reproduced)hit.push({move:i,cell:m.path.split(' ')[i],fell:r.extras.length});}console.log(JSON.stringify(hit));")
    done = sp.run(['node', '-e', code], input=json.dumps(move), capture_output=True, text=True, cwd=ROOT, timeout=600)
    return json.loads(done.stdout)


SHAPE_FIXTURE = ROOT / 'phone' / 'fixtures' / 'puzzle-route' / 'relic-bar2-goend.json'


def shape_goend(root, out=print):
    """Issue #4: the one recorded board with a shape plate and the GO and END marks (sat-1212/relic, boss bar 2) through the readers and the new planner.
    Returns a dict of facts; every `ok_` key must be True. BEFORE = the options that existed (the reader of --puzzle on the capture)."""
    import cv2
    import tempfile
    sys.path.insert(0, str(HERE))
    import marks
    fixture = json.loads(SHAPE_FIXTURE.read_text(encoding='utf-8'))
    folder = root / 'sat-1212' / 'relic'
    capture = folder / '360-3.png'
    frame = frame_of(capture)
    facts = {}
    # 1. the colours: the real reader on the capture (the outline is skipped with --outline-ignored, as turn.py does for a team that ignores the shape)
    full = cv2.resize(frame, (1080, 2340), interpolation=cv2.INTER_NEAREST)
    done = sp.run(['node', str(ROOT / 'phone' / 'autospin.js'), '--turn-frame', '--dry', '--inspect-cells', '--cell-rgb', '--outline-ignored'], input=cv2.cvtColor(full, cv2.COLOR_BGR2RGBA).tobytes(),
                  stdout=sp.PIPE, stderr=sp.STDOUT, cwd=ROOT, timeout=180)
    text = done.stdout.decode('utf-8', 'replace')
    labels = [e.split(':')[0] for e in text.split('CELL_RGB=')[1].split()[0].split(',')]
    typed = [t for row in fixture['rows'] for t in row.split()]
    plain = [i for i in range(30) if labels[i] in LETTER]
    facts['reader_plain_cells'] = len(plain)
    facts['ok_reader_colours_equal_typed'] = all(LETTER[labels[i]] == typed[i] for i in plain) and all(LETTER.get(labels[i].rstrip('+^#'), '?') == typed[i] for i in range(30))
    facts['reader_other_cells'] = {f'{i % 6},{i // 6}': labels[i] for i in range(30) if i not in plain}
    facts['ok_board_file_equals_fixture'] = [' '.join(line.split()) for line in (folder / 'w6b2.board').read_text().splitlines() if line.strip()] == fixture['rows']
    # 2. the marks: the marks reader of the tools on the capture and on the planning capture of the move that was sent
    go, end = marks.find_go(frame), marks.find_end(frame)
    ref = frame_of(folder / 'b2t1.ref.raw')
    facts['go'], facts['end'] = go, end
    facts['ok_marks_equal_fixture'] = go is not None and end is not None and f'{go[0]},{go[1]}' == fixture['start'] and f'{end[0]},{end[1]}' == fixture['end'] and marks.find_go(ref) == go and marks.find_end(ref) == end
    # 3. BEFORE: --puzzle on the capture (the outline and the cells from the capture)
    node = ['node', '-r', str(ROOT / 'phone' / 'work-clock-preload.js'), str(ROOT / 'phone' / 'autospin.js')]
    before = sp.run([*node, '--puzzle', 'auto', '--puzzle-image', str(capture), '--dry'], capture_output=True, text=True, cwd=ROOT, timeout=300)
    facts['before'] = (before.stdout + before.stderr).strip().splitlines()[-1][:200].replace('[BENCH] ', '') if (before.stdout + before.stderr).strip() else ''
    facts['before_error'] = next((line for line in (before.stdout + before.stderr).splitlines() if 'ERROR=' in line), '')
    facts['ok_before_refuses'] = before.returncode != 0 and 'Uncertain or modified puzzle cell 2,0' in facts['before_error'] and 'PUZZLE_PLAN' not in before.stdout
    # 4. AFTER: the outline from the capture, the colours typed, the two cells from the marks reader
    with tempfile.TemporaryDirectory(prefix='replay131-') as tmp:
        board = Path(tmp) / 'typed.board'
        board.write_text('\n'.join(fixture['rows']) + '\n')
        after = sp.run([*node, '--puzzle', 'auto', '--puzzle-image', str(capture), '--board', str(board), '--start', fixture['start'], '--end', fixture['end'], '--dry', '--max-moves', '30'],
                       capture_output=True, text=True, cwd=ROOT, timeout=600)
    lines = after.stdout.splitlines()
    facts['after'] = [line for line in lines if any(k in line for k in ('PUZZLE_PIN=', 'PUZZLE_MASK=', 'PUZZLE_FLOOR=', 'PUZZLE_PLAN=', 'PUZZLE_CANNOT=', 'DRY_RUN'))]
    facts['ok_outline_read_from_capture'] = any(line == f'[TOS] PUZZLE_MASK={fixture["mask"]} source=detected' for line in lines)
    plan = re.search(r'PUZZLE_PLAN=(\w+) first=(\d+) moves=(\d+) path=([0-9, ]+)', after.stdout)
    facts['ok_plan'] = False
    if plan:
        route = [tuple(map(int, c.split(','))) for c in plan.group(4).split()]
        flat = list(typed)
        for a, b in zip(route, route[1:]):
            if abs(a[0] - b[0]) + abs(a[1] - b[1]) != 1:
                break
            i, j = a[1] * 6 + a[0], b[1] * 6 + b[0]
            flat[i], flat[j] = flat[j], flat[i]
        else:
            cells = [tuple(map(int, c.split(','))) for c in fixture['mask'].split(';')]
            colour = flat[cells[0][1] * 6 + cells[0][0]]
            beside = {(x + dx, y + dy) for x, y in cells for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)) if 0 <= x + dx < 6 and 0 <= y + dy < 5} - set(cells)
            facts['ok_plan'] = (f'{route[0][0]},{route[0][1]}' == fixture['start'] and f'{route[-1][0]},{route[-1][1]}' == fixture['end'] and len(route) - 1 <= 30
                                and all(flat[y * 6 + x] == colour for x, y in cells) and all(flat[y * 6 + x] != colour for x, y in beside))
            facts['plan'] = dict(colour=plan.group(1), first=int(plan.group(2)), moves=int(plan.group(3)))
    out(f'shape with GO and END (sat-1212/relic/360-3.png): reader colours equal the typed board on {facts["reader_plain_cells"]} plain cells, other cells {facts["reader_other_cells"]}; marks reader GO {go} END {end}')
    out(f'  BEFORE: {facts["before_error"] or facts["before"]}')
    for line in facts['after']:
        out(f'  AFTER:  {line}')
    out('  ' + ' '.join(f'{k}={v}' for k, v in facts.items() if k.startswith('ok_')))
    return facts


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--models', action='store_true', help='print every reading of the rule, not only the rule')
    p.add_argument('--corners', action='store_true', help='for a move that is not reproduced: is it when one cell of the route was not touched')
    p.add_argument('--write-fixture', action='store_true')
    p.add_argument('--part', choices=['convert', 'shape', 'both'], default='both', help='convert = the recorded moves of issue #5, shape = the recorded board of issue #4')
    p.add_argument('--json', type=Path)
    a = p.parse_args(argv)
    root = shots()
    if root is None:
        print('replay131: the recordings (phone/screenshots/preset-run/s2, sun-play) are not on this machine: nothing replayed')
        return 3
    shape_status = 0
    if a.part in ('shape', 'both'):
        facts = shape_goend(root)
        shape_status = 0 if all(v for k, v in facts.items() if k.startswith('ok_')) else 1
        if a.part == 'shape':
            return shape_status
    moves = read_moves(root)
    video = video_states(root)
    for state in video:
        print(f'video h1.mp4 frame {state["frame"]}: route cells {state["route"]}')
    code, lines = node_replay(moves, ['--models'] if a.models else [])
    for line in lines:
        print(line)
    result = {line.split()[1][5:]: ('reproduced' if 'result=reproduced' in line else 'not-reproduced') for line in lines if ' model=rule ' in line}
    corners = {}
    if a.corners or a.write_fixture:
        for move in moves:
            if result.get(move['name']) == 'not-reproduced':
                corners[move['name']] = corner_question(move)
                print(f'corner question {move["name"]}: reproduced when the cell of one move is not touched: {corners[move["name"]] or "never"}')
    status = 0
    if a.write_fixture:
        for move in moves:
            move['expect'] = result.get(move['name'], 'no-settled-board')
            if move['name'] in corners:
                move['reproduced_when_one_cell_is_not_touched'] = corners[move['name']]
        FIXTURE.parent.mkdir(parents=True, exist_ok=True)
        FIXTURE.write_text(json.dumps(dict(
            note='Work order 131: the recorded moves of the forced team P2 as typed boards (replay131.py --write-fixture reads them from the recordings with the real reader). '
                 'Tokens: colour letter, `*` = enhanced race rune (eye badge), `e` = enhanced rune without a badge. expect = what the rule of phone/convert-start.js gives.',
            moves=moves, video=dict(move=VIDEO[0], file=VIDEO[1], frames_per_second=42, states=video,
                                    note='the reader on single frames of the screen recording of h1: the token of every route cell, `?` = covered by the finger or by a moving rune')), indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
        print(f'wrote {FIXTURE.relative_to(ROOT)}')
    else:
        kept = json.loads(FIXTURE.read_text(encoding='utf-8'))
        for now, old in zip(moves, kept['moves']):
            for key in ('name', 'before', 'path', 'after'):
                if now[key] != old[key]:
                    status = 1
                    print(f'DIFFERENT {now["name"]} {key}: the recording gives {now[key]}, the fixture has {old[key]}')
            if now['name'] in corners and corners[now['name']] != old.get('reproduced_when_one_cell_is_not_touched'):
                status = 1
                print(f'DIFFERENT {now["name"]}: the corner question gives {corners[now["name"]]}, the fixture has {old.get("reproduced_when_one_cell_is_not_touched")}')
            if result.get(now['name'], 'no-settled-board') != old['expect']:
                status = 1
                print(f'DIFFERENT {now["name"]}: result {result.get(now["name"])}, the fixture expects {old["expect"]}')
        if len(moves) != len(kept['moves']) or video != kept['video']['states']:
            status = 1
            print('DIFFERENT: the number of moves or the video states')
        print('fixture equals the recordings: ' + ('yes' if status == 0 else 'NO'))
    if a.json:
        a.json.write_text(json.dumps(dict(moves=moves, video=video, lines=lines, corners=corners), indent=1, ensure_ascii=False), encoding='utf-8')
    return status or shape_status


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.exit(main())
