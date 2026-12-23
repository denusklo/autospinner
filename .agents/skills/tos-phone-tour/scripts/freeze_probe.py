"""Review saved weather, reveal, and orb evidence. No device access or solver calls."""
import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import sys

import cv2
import numpy as np

from drag import points, route
import touch_profile

HERE = Path(__file__).resolve().parent
FIXTURES = HERE / 'fixtures/freeze-archive'
WEATHER = {'cursor': {(3, 4), (3, 3), (3, 2)}, 'w4': {(3, 3), (3, 2), (3, 1)},
           'w7': {(5, 0), (4, 0)}}  # Occluded or moved cells in the three archived pairs.
BASE = dict(water='w', fire='f', wood='g', light='l', dark='d', heart='h')

# The move-time budget of a freeze probe, calibrated from the timer bar in ten recordings (work order 119, issue #44; `--archive budget` prints the table).
PACKET_S = 0.02        # one touch packet: 0.017 to 0.020 s measured on routes of 4 to 14 moves (the cost that freeze_live.py assumes)
RESUME_LOSS_S = 0.7    # game time that is gone when the game runs again, and that the host clock does not see: 0.27 to 0.59 s measured
MARGIN_S = 0.3         # on top of the largest measured loss
BAR_FULL, BAR_EMPTY = 1027, 100   # the ends of the timer bar in a 1080 px wide frame


def image(name, shape):
    data = (FIXTURES / name).read_bytes()
    im = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_UNCHANGED)
    if im is None or im.shape != shape or im.dtype != np.uint8:
        raise ValueError(f'Invalid archive crop: {name}')
    return im


def crack_mask(color):
    hsv = cv2.cvtColor(color, cv2.COLOR_BGR2HSV)
    return cv2.inRange(hsv, (0, 0, 216), (179, 44, 255))


def weather(case):
    # Each half contains the 30 native color crops from one archived observation.
    mask = crack_mask(image(case + '-color.png', (1200, 720, 3)))
    before, after = (mask != 0).reshape(2, 5, 120, 6, 120).mean(axis=(2, 4))
    return [dict(col=x, row=y, score=round(float(after[y, x]), 3))
            for y in range(5) for x in range(6) if (x, y) not in WEATHER[case]
            and after[y, x] > .07 and after[y, x] - before[y, x] > .05]


def overlay_hue(crop):
    """Independent color evidence for the two labeled archive crops."""
    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
    hues = hsv[:, :, 0][(hsv[:, :, 1] > 120) & (hsv[:, :, 2] > 120)]
    if hues.size >= 2000:
        h = np.median(hues)
        if h <= 12 or h >= 175:
            return 'fire'
        if 90 <= h <= 125:
            return 'water'
    return None  # No other overlay colors have evidence in this case.


def reveal():
    # Only the nearest neighbors for these 30 archived cells are part of this fixture.
    tools = str(HERE.parents[3] / 'phone/tools')
    if tools not in sys.path:
        sys.path.insert(0, tools)
    from train_cell_classifier import features

    model = (FIXTURES/'285-neighbors-v1.npz').read_bytes()
    if sha256(model).hexdigest() != '1f7a81671b395d55142a73e5330009a42864b93a5d526d33832d027c0460e1e4':
        raise ValueError('Archive test model checksum mismatch.')
    board = image('285-board.png', (160, 192, 3))
    overlays = image('285-overlays.png', (110, 220, 3))
    overlay_labels = {i: overlay_hue(c) for i, c in zip((9, 15), np.hsplit(overlays, 2))}
    labels = []
    with np.load(BytesIO(model), allow_pickle=False) as m:
        for row in np.vsplit(board, 5):
            for cell in np.hsplit(row, 6):
                d = np.linalg.norm(m['x'] - features(cell), axis=1)
                j = int(d.argmin())
                confidence, base = 1 / (1 + d[j]), str(m['base'][j])
                i = len(labels)
                accepted = (overlay_labels[i] == base if i in overlay_labels else confidence >= .55)
                labels.append(BASE.get(base, '?') if accepted and np.isfinite(confidence) else '?')
    return [''.join(labels[i:i+6]) for i in range(0, 30, 6)]


def orb_count(path):
    # Read a saved answer once. Missing, ambiguous, and out-of-range counts remain unknown.
    try:
        with path.open('rb') as f:
            data = f.read(33)
    except FileNotFoundError:
        return None
    value = data.strip()
    return int(value) if len(data) <= 32 and value in (b'3', b'4', b'5') else None


def plan_board(text):
    # Both spellings of the separator occur in the original logs.
    dash = '\u2014'
    headers = {f'[TOS] BOARD {sep} DETECTED' for sep in (dash, dash.encode().decode('cp1252'))}
    lines = text.splitlines()
    starts = [i for i, line in enumerate(lines) if line in headers]
    solves = [i for i, line in enumerate(lines) if line.startswith('[TOS] SOLVE ')]
    if len(starts) != 1 or len(solves) != 1 or starts[0] >= solves[0]:
        raise ValueError('Missing or ambiguous input board in plan.')
    rows = []
    for line in lines[starts[0]+1:solves[0]]:
        if not line.startswith('[TOS] r'):
            continue
        m = re.fullmatch(rf'\[TOS\] r{len(rows)}\s+\|([^\r\n]+)\|', line)
        labels = m[1].split('|') if m else []
        if len(labels) != 6 or any(s.strip().lower() not in BASE for s in labels):
            raise ValueError('Invalid row in plan input board.')
        rows.append(''.join(BASE[s.strip().lower()] for s in labels))
    if len(rows) != 5:
        raise ValueError('Incomplete plan input board.')
    return rows


def saved_board(name):
    return [''.join(row.split()) for row in (FIXTURES/name).read_text(encoding='ascii').splitlines()]


def first_batch(rows, path):
    """Replay a validated route on an ordinary board. Count groups before gravity or refills."""
    board = np.array([list(row) for row in rows])
    for (x,y),(u,v) in zip(path, path[1:]):
        board[y,x], board[v,u] = board[v,u], board[y,x]

    marked = np.zeros(board.shape, dtype=bool)
    for cells, mask in ((board, marked), (board.T, marked.T)):
        triples = (cells[:, :-2] == cells[:, 1:-1]) & (cells[:, 1:-1] == cells[:, 2:])
        for shift in (0, 1, 2):
            mask[:, shift:shift+triples.shape[1]] |= triples
    count = 0
    for color in np.unique(board[marked]):
        matched = (marked & (board == color)).astype(np.uint8)
        components, _ = cv2.connectedComponents(matched, connectivity=4)
        count += components - 1  # Do not count the background.
    return count


def audit_plan(name, start, *, expected_rows, blocked=(), exact=None):
    text = (FIXTURES/name).read_text(encoding='utf-8-sig')
    if not re.search(r'(?m)^\[TOS\] DRY_RUN=1(?: \(no touch sent\))?\s*\Z', text):
        raise ValueError('Missing final dry-run marker.')
    path = route(text)  # Refuses MISS, ABORT, multiple routes, and nonadjacent steps.
    if plan_board(text) != expected_rows:
        raise ValueError('Plan input board does not match the observed board.')
    solve = next(line for line in text.splitlines() if line.startswith('[TOS] SOLVE '))
    first = [token for token in solve.split() if token.startswith('first=')]
    if path[0] != start or set(blocked).intersection(path) or len(first) != 1:
        raise ValueError('Archived route disagrees with the start, blocked cells, or solve record.')
    actual = first_batch(expected_rows, path)
    if first[0] != f'first={actual}' or (exact is not None and actual != exact):
        raise ValueError(f'First-batch count mismatch (replay: {actual}, log: {first[0]}, target: {exact}).')
    return dict(moves=len(path)-1, first_combos=actual)


def move_time(samples):
    """Total move time in seconds from (video time, right end of the timer bar) samples of the running game before the stop: the bar shrinks at a constant speed."""
    t, x = np.array(samples, dtype=float).T
    speed = -np.polyfit(t, x, 1)[0]
    if len(t) < 5 or not np.isfinite(speed) or speed < 10:   # 10 px/s: a move time of 93 s
        raise ValueError('The timer bar samples do not shrink: no move time.')
    return float((BAR_FULL - BAR_EMPTY) / speed)


def move_budget(total):
    """The safe `--move-budget` of freeze_live.py for a team and stage with TOTAL seconds of move time."""
    budget = total - RESUME_LOSS_S - MARGIN_S
    if not np.isfinite(total) or budget < .1:
        raise ValueError(f'No budget for a move time of {total} s.')
    return budget


def route_fits(packets, active, budget):
    """(fits, needed, left): the rule of freeze_live.py. ACTIVE is the running game time since DOWN; the frozen time does not count."""
    need, left = packets * PACKET_S, budget - active
    return need < left, need, left


def budget_cases():
    """The recorded probes: the measured move time, the freeze, the loss at the resume, and the verdict of the rule with the old default (5 s) and with the measured time."""
    rows = {}
    for name, c in json.loads((FIXTURES/'budget-cases.json').read_text(encoding='utf-8')).items():
        total = move_time(c['bar_before'])
        speed = (BAR_FULL - BAR_EMPTY) / total
        row = dict(move_time=round(total, 1), frozen=round(c['resume'] - c['stop'], 1), budget=round(move_budget(total), 1), sent=c['sent'])
        if c['bar_after']:
            t, x = np.array(c['bar_after']).T
            used = (BAR_FULL - x) / speed
            row['resume_loss'] = round(float(np.median(used - (t - c['resume']))) - (c['stop'] - c['bar_before'][0][0]), 2)
        if c['path']:
            path = [tuple(map(int, cell.split(','))) for cell in c['path'].split()]
            row['packets'] = len(list(points(path, touch_profile.CONSERVATIVE)))
        if 'logged' in c:
            active = 5.0 - c['logged']['left']   # these runs had the default budget of 5 s
            old, need, left = route_fits(row['packets'], active, 5.0)
            new, _, new_left = route_fits(row['packets'], active, move_budget(total))
            row.update(needed=round(need, 1), left_default=round(left, 1), fits_default=old, left_measured=round(new_left, 1), fits_measured=new)
        rows[name] = row
    return rows


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument('--archive', action='store_true', help='Audit saved evidence only. No touch outcome.')
    modes = p.add_subparsers(dest='mode', required=True)
    modes.add_parser('weather').add_argument('case', choices=WEATHER)
    modes.add_parser('reveal')
    modes.add_parser('orbs').add_argument('--answer', type=Path, help='Explicit saved answer file.')
    modes.add_parser('budget', help='The recorded probes against the move-time budget rule.')
    a = p.parse_args(argv)
    result = dict(mode=a.mode, archive_only=True, down_attempted=False, complete=False)
    try:
        if not a.archive:
            raise ValueError('No device controller. Specify --archive to review saved evidence.')
        if a.mode == 'weather':
            marks = weather(a.case)
            result.update(case=a.case, candidates=marks)
            if a.case == 'w7':
                result['plan'] = audit_plan('w7-plan.txt', (5, 0), expected_rows=saved_board('w7-board.txt'),
                                            blocked={(m['col'], m['row']) for m in marks})
            result['complete'] = True
        elif a.mode == 'budget':
            result.update(cases=budget_cases(), complete=True)
        elif a.mode == 'reveal':
            rows = reveal()
            result.update(rows=rows)
            if all('?' not in row for row in rows):
                result.update(plan=audit_plan('285-plan.txt', (3, 2), expected_rows=rows), complete=True)
        else:
            n = orb_count(a.answer) if a.answer else None
            result.update(count=n)
            if n is not None:
                result.update(plan=audit_plan(f'703-plan-{n}.txt', (3, 2), expected_rows=saved_board('703-board.txt'),
                                              exact=n), complete=True)
    except (OSError, ValueError, KeyError, ImportError, cv2.error) as e:
        result['error'] = str(e)
    print(json.dumps(result))
    return 0 if result['complete'] else 1


if __name__ == '__main__':
    sys.exit(main())
