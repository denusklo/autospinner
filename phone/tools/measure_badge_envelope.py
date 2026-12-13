"""Measure what a CLEAN badge rune looks like, per colour, and write it into phone/tools/known-kinds.json (work order 85, review round 2). Run with the repository .venv Python.

Why: the old mean-colour reader flags many clean badge cells with `^`, so its flag cannot tell a clean badge rune from a sticky glow, a shock, a GO tag, an END mark or a
Pandora skull. The kind race_badge therefore needs POSITIVE evidence that nothing else is on the cell (phone/badge-overlays.js): the centre of the cell (mean saturation,
mean value, mean Sobel gradient of the disc of radius 20: the numbers of state_kinds.haze) must lie inside the range of the clean cells of the same colour, plus a margin.

Sources (read only, the commander's checked boards): arena-1214/cmd/*.board (butterfly), preset-run/s3 c1-c6, preset-run/s2 c1-c3, sun-play c1-c3 (eye), each with its .ref.raw.
NOT clean, left out: a cell that state_kinds.hazy() calls hazy (sticky glow, shock), a cell under a GO, END or skull mark or a no-entry sign or lock glow (marks.analyse), and the cells
in NOT_CLEAN (shocked runes that are not hazy in that phase). Also writes phone/tools/badge-marks.json (the GO glyph template of marks.py as bytes) and the thresholds of the
alarms with the largest value that a clean cell shows, so that the data says how far each limit is from the clean cells.
"""
import base64
import collections
import glob
import json
import os
from pathlib import Path
import sys

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / '.agents/skills/tos-phone-tour/scripts'))
import marks
import state_kinds

SHOTS = Path(os.environ.get('TOS_SHOTS') or 'C:/Projects/autospinner/phone/screenshots')
SOURCES = [SHOTS / 'arena-1214/cmd' / Path(p).stem for p in sorted(glob.glob(str(SHOTS / 'arena-1214/cmd/*.board')))] \
    + [SHOTS / f for f in [f'preset-run/s3/c{i}' for i in range(1, 7)] + [f'preset-run/s2/c{i}' for i in (1, 2, 3)] + [f'sun-play/c{i}' for i in (1, 2, 3)]]
NOT_CLEAN = {('b2w2', 3, 4), ('b1w4c', 5, 0)}   # shocked runes that read as plain in that phase (review 85 round 2)
MARGIN = dict(s=10, v=6, g=15)
LETTER = dict(Water='w', Fire='f', Wood='g', Light='l', Dark='d', Heart='h')


def main():
    stats = collections.defaultdict(list)
    left_out = []
    go_clean, runs_clean, grey_clean = [], [], []
    for base in SOURCES:
        if not (base.with_suffix('.ref.raw').exists() and base.with_suffix('.board').exists()):
            continue
        rows = sum([l.split() for l in base.with_suffix('.board').read_text().strip().splitlines()], [])
        raw = base.with_suffix('.ref.raw').read_bytes()
        frame = cv2.cvtColor(np.frombuffer(raw, np.uint8).reshape(1170, 540, 3), cv2.COLOR_RGB2BGR)
        found = marks.analyse(frame)
        marked = set(found.skulls) | {found.go, found.end} | set(found.noentry) | set(found.locked)
        board = marks.board(frame)
        spikes, go = marks.spike_runs(frame), marks.go_scores(frame)
        for i in range(30):
            x, y = i % 6, i // 6
            cell = marks.cell_of(board, x, y)
            s, v, g = state_kinds.haze(cell)
            if state_kinds.hazy(cell) or (x, y) in marked or (base.name, x, y) in NOT_CLEAN:
                left_out.append((base.name, x, y, rows[i]))
                continue
            stats[rows[i]].append((s, v, g))
            hsv = cv2.cvtColor(cell, cv2.COLOR_BGR2HSV).astype(int)
            grey_clean.append(float(((hsv[..., 1] < 60) & (hsv[..., 2] > 90) & (hsv[..., 2] < 210))[45:88, 50:88].mean()))
            runs_clean.append(int(spikes[y, x]))
            go_clean.append(float(go[y, x]))
    ranges = {k: {n: [round(float(min(a[j] for a in v)), 1), round(float(max(a[j] for a in v)), 1)] for j, n in enumerate('svg')} for k, v in sorted(stats.items())}
    path = HERE / 'known-kinds.json'
    data = json.loads(path.read_text(encoding='utf-8'))
    colour = data['kinds']['race_badge']['colour']
    colour['envelope'] = dict(
        what='Range of the mean saturation (s), mean value (v) and mean Sobel gradient (g) of the central disc of radius 20 (state_kinds.haze) of the CLEAN badge runes of each colour '
             f'({sum(len(v) for v in stats.values())} cells of {len(SOURCES)} recorded boards of 2026-12-13/14; cells that are hazy or under a GO, END, skull, no-entry or lock mark are left out), '
             'and the margin added on each side. A cell outside it carries a glow or an overlay and is not accepted as a plain badge rune. Written by phone/tools/measure_badge_envelope.py.',
        margin=MARGIN, ranges=ranges)
    data['kinds']['race_badge']['marks'] = dict(
        what='Alarms of phone/badge-overlays.js, ports of marks.py (GO glyph correlation, END spikes, skull) that do not depend on marks.py finding GO first. The limit is the value of marks.py (GO 0.6, '
             'END 6 runs) or a value far above the clean cells (skull grey share); the clean maximum measured on the same cells is stored beside it.',
        go_min=marks.GO_MIN, go_clean_max=round(max(go_clean), 2), end_runs_min=marks.END_MIN, end_runs_clean_max=max(runs_clean),
        skull_grey_min=0.08, skull_grey_clean_max=round(max(grey_clean), 3))
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    gray = cv2.imread(str(ROOT / '.agents/skills/tos-phone-tour/scripts/fixtures/marks/go.png'), cv2.IMREAD_GRAYSCALE)
    (HERE / 'badge-marks.json').write_text(json.dumps(dict(
        what='The white GO glyph template of marks.py (fixtures/marks/go.png) as gray bytes, for the GO alarm of phone/badge-overlays.js. Written by phone/tools/measure_badge_envelope.py.',
        go=dict(rows=int(gray.shape[0]), cols=int(gray.shape[1]), gray_base64=base64.b64encode(gray.tobytes()).decode())), indent=1), encoding='utf-8')
    print('clean cells', sum(len(v) for v in stats.values()), 'left out', len(left_out))
    print(json.dumps(ranges))
    print('go clean max', max(go_clean), 'runs clean max', max(runs_clean), 'grey clean max', max(grey_clean))


if __name__ == '__main__':
    main()
