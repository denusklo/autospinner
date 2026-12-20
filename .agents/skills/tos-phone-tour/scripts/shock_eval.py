"""The measurement of work order 101 (issue #64): shocked runes of every colour over the recorded capture series. No device access, read-only.

    python shock_eval.py [--table | --single | --counts | --spacing]      prints markdown tables (about 1 to 3 minutes for --table, shorter for the others)

Evidence (read by absolute path, never copied): `phone/screenshots/free-1218/` (LABELS.md: every rune of the skill colour is shocked; 8 captures per colour, runes with the eye badge; LABELS.md says "0.25 s apart", the FILE TIMES say 1.40 to 1.55 s: `adb exec-out screencap -p` of about 1.2 s plus `sleep 0.25`, see capture_gaps)
and `phone/screenshots/pot-1217/` (潛能解放: Wood and Light shocked in w2g3_1..6 at 3,1 and 0,2; Heart and Light shocked in w2g4_1..6 (6 captures) and m3/s1..8 (8 captures) at 0,1 and 4,2; true colours from the boards
that the commander typed, w2b2.txt and w2b3.txt). The plain cells of the same boards and 9 boards without a shocked rune (b_goend*, c_glass*, e_buoy: GO/END marks, glass shields, a buoy)
are the negatives. HOLD-OUT: the box limits of shock_colour.BOX were fitted on the 8-capture minimum images of the five free-1218 series (Water, Fire, Wood, Light, Dark; the symbol limits
are those of work order 96, fitted on other data); pot-1217 (Wood, Light x2) is held out; its Heart is NOT held out (the only Heart sample: it set the Heart box).
"""
import itertools
import os
import subprocess as sp
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import marks
import shock_colour

FREE_TRUTH = {'a_water': ('Water', ['0,1', '4,1', '5,1', '4,2', '5,2', '3,4']), 'a_fire': ('Fire', ['0,0', '1,0', '1,1', '2,1', '0,2', '5,3', '5,4']),
              'a_wood': ('Wood', ['1,0', '1,1']), 'a_light': ('Light', ['3,0', '3,1', '3,4']), 'a_dark': ('Dark', ['4,1', '1,2'])}
NEGATIVE_DIRS = ['b_goend', 'b_goend28', 'b_goend29', 'c_glass', 'c_glass_f', 'c_glass_g', 'c_glass_l', 'c_glass_d', 'e_buoy']
COLOURS = ['Water', 'Fire', 'Wood', 'Light', 'Dark', 'Heart']


def shots():
    found = [Path(os.environ['TOS_SHOTS'])] if os.environ.get('TOS_SHOTS') else [HERE.parents[3] / 'phone/screenshots']
    done = sp.run(['git', '-C', str(HERE), 'rev-parse', '--path-format=absolute', '--git-common-dir'], capture_output=True, text=True)
    if done.returncode == 0:
        found.append(Path(done.stdout.strip()).parent / 'phone' / 'screenshots')
    return next((c for c in found if (c / 'pot-1217').is_dir() and (c / 'free-1218').is_dir()), None)


def cells_of(tokens):
    return [tuple(map(int, t.split(','))) for t in tokens]


def labelled_series(root):
    """{name: (frames, {shocked cell: true colour}, source)}: the seven labelled series."""
    free, pot = root / 'free-1218', root / 'pot-1217'
    out = {}
    for d, (colour, tokens) in FREE_TRUTH.items():
        out[d] = ([shock_colour.load(free / d / f's{i}.png') for i in range(1, 9)], {c: colour for c in cells_of(tokens)}, 'free-1218')
    out['w2g3'] = ([shock_colour.load(pot / f'w2g3_{i}.png') for i in range(1, 7)], {(3, 1): 'Wood', (0, 2): 'Light'}, 'pot-1217')
    out['w2g4'] = ([shock_colour.load(pot / f'w2g4_{i}.png') for i in range(1, 7)], {(0, 1): 'Heart', (4, 2): 'Light'}, 'pot-1217')
    out['m3'] = ([shock_colour.load(pot / f'm3/s{i}.png') for i in range(1, 9)], {(0, 1): 'Heart', (4, 2): 'Light'}, 'pot-1217')
    return out


def series_files(root):
    """{series name: [capture files]} of the labelled series (the same order as labelled_series)."""
    free, pot = root / 'free-1218', root / 'pot-1217'
    out = {d: [free / d / f's{i}.png' for i in range(1, 9)] for d in FREE_TRUTH}
    out['w2g3'] = [pot / f'w2g3_{i}.png' for i in range(1, 7)]
    out['w2g4'] = [pot / f'w2g4_{i}.png' for i in range(1, 7)]
    out['m3'] = [pot / f'm3/s{i}.png' for i in range(1, 9)]
    return out


def capture_gaps(root):
    """{series name: [seconds between neighbouring captures, from the file modification times]}. The recording script wrote each capture when `screencap` ended."""
    return {name: [round(b.stat().st_mtime - a.stat().st_mtime, 2) for a, b in zip(files, files[1:])] for name, files in series_files(root).items()}


def mean_gap(root):
    gaps = [g for v in capture_gaps(root).values() for g in v]
    return sum(gaps) / len(gaps)


def negative_series(root):
    return {d: [shock_colour.load(root / 'free-1218' / d / f's{i}.png') for i in range(1, 9)] for d in NEGATIVE_DIRS}


def outcome(reading, truth):
    return 'no answer' if reading['colour'] is None else 'right' if reading['colour'] == truth else 'WRONG'


def table(root):
    """Per colour: series, cells, shocked recognised, maybe only, missed, colour right / no answer / WRONG, and plain cells of the same boards that read shocked or maybe."""
    rows = defaultdict(Counter)
    detail = []
    for name, (frames, truth, source) in labelled_series(root).items():
        looks = shock_colour.look_series(frames)
        for colour in set(truth.values()):
            rows[colour]['series'] += 1
        for cell, colour in truth.items():
            r = rows[colour]
            r['cells'] += 1
            r[looks[cell]['state']] += 1
            reading = shock_colour.read_series(frames, cell)
            r[outcome(reading, colour)] += 1
            detail.append((name, source, cell, colour, looks[cell]['state'], reading['colour'], reading['confidence'], reading['reason']))
        for cell, look in looks.items():
            if cell not in truth:
                rows['plain']['cells'] += 1
                rows['plain'][look['state']] += 1
    return rows, detail


def negatives(root):
    """The 30 cells of every board without a shocked rune: how many read shocked, maybe, plain (and which cells are not plain)."""
    result = Counter()
    which = []
    for name, frames in negative_series(root).items():
        for cell, look in shock_colour.look_series(frames).items():
            result['cells'] += 1
            result[look['state']] += 1
            if look['state'] != 'plain':
                which.append((name, cell, look['state'], look['hits'], look['pulse']))
    result['which'] = which
    return result


def render_table(root):
    rows, detail = table(root)
    lines = ['| colour | series | shocked cells | recognised (series) | only "maybe" | missed | colour right | no answer | WRONG |', '|---|---|---|---|---|---|---|---|---|']
    total = Counter()
    for c in COLOURS:
        r = rows[c]
        total.update(r)
        lines.append(f"| {c} | {r['series']} | {r['cells']} | {r['shocked']} | {r['maybe']} | {r['plain']} | {r['right']} | {r['no answer']} | {r['WRONG']} |")
    lines.append(f"| all | {total['series']} | {total['cells']} | {total['shocked']} | {total['maybe']} | {total['plain']} | {total['right']} | {total['no answer']} | {total['WRONG']} |")
    p = rows['plain']
    lines += ['', f"Plain cells of the same 7 boards: {p['cells']}; read shocked {p['shocked']}; read maybe {p['maybe']}; plain {p['plain']}."]
    n = negatives(root)
    lines.append(f"Plain cells of the 9 boards without a shocked rune (GO/END, glass, buoy): {n['cells']}; shocked {n['shocked']}; maybe {n['maybe']}; plain {n['plain']}. Not plain: {n['which']}")
    lines += ['', '| series | cell | true | state | colour | confidence | reason |', '|---|---|---|---|---|---|---|']
    for name, source, cell, colour, state, got, conf, reason in detail:
        lines.append(f'| {name} | {cell[0]},{cell[1]} | {colour} | {state} | {got or "no answer"} | {conf} | {reason[:70]} |')
    return '\n'.join(lines)


def counts(root, every=1):
    """Every subset of 4 to 8 captures of each series (6 or 8 captures long): right / no answer / WRONG per colour and capture count."""
    tab = defaultdict(Counter)
    wrong = []
    for name, (frames, truth, source) in labelled_series(root).items():
        n = len(frames)
        for m in range(4, n + 1):
            for idx in list(itertools.combinations(range(n), m))[::every]:
                for cell, colour in truth.items():
                    got = shock_colour.read_series([frames[i] for i in idx], cell)
                    result = outcome(got, colour)
                    tab[(colour, m)][result] += 1
                    if result == 'WRONG':
                        wrong.append((name, cell, idx, got['colour']))
    lines = ['| colour | captures | readings | right | no answer | WRONG |', '|---|---|---|---|---|---|']
    for colour in COLOURS:
        for m in range(4, 9):
            c = tab.get((colour, m))
            if c:
                lines.append(f"| {colour} | {m} | {sum(c.values())} | {c['right']} | {c['no answer']} | {c['WRONG']} |")
    lines.append(f'\nWRONG readings: {len(wrong)} {wrong[:5]}')
    return '\n'.join(lines)


def single(root):
    """What ONE capture gives: the white test and the lightning per capture on the shocked cells, the false rate on plain cells, and the colour read from one capture."""
    series = labelled_series(root)
    by = defaultdict(Counter)
    plain = Counter()
    for name, (frames, truth, source) in series.items():
        for frame in frames:
            seen = shock_colour.look_frame(frame)
            for cell in [(x, y) for y in range(5) for x in range(6)]:
                if cell in truth:
                    r = by[truth[cell]]
                    r['readings'] += 1
                    r[seen.get(cell, 'not seen')] += 1
                    got = shock_colour.colour_of_one(frame, cell)
                    r['colour ' + ('none' if got is None else 'right' if got == truth[cell] else 'WRONG')] += 1
                else:
                    plain['readings'] += 1
                    plain[seen.get(cell, 'plain')] += 1
    lines = ['| colour | one-capture readings | white test: shocked | lightning only: maybe | not seen | colour from one capture: right | none | WRONG |', '|---|---|---|---|---|---|---|---|']
    for c in COLOURS:
        r = by[c]
        lines.append(f"| {c} | {r['readings']} | {r['shocked']} | {r['maybe']} | {r['not seen']} | {r['colour right']} | {r['colour none']} | {r['colour WRONG']} |")
    lines.append(f"\nPlain cells of the same boards, one capture each: {plain['readings']} readings; white test {plain['shocked']}; lightning only {plain['maybe']}; plain {plain['plain']}.")
    neg = Counter()
    for frames in negative_series(root).values():
        for frame in frames:
            seen = shock_colour.look_frame(frame)
            neg['readings'] += 30
            neg['shocked'] += sum(v == 'shocked' for v in seen.values())
            neg['maybe'] += sum(v == 'maybe' for v in seen.values())
    lines.append(f"Plain cells of the 9 negative boards, one capture each: {neg['readings']} readings; white test {neg['shocked']}; lightning only {neg['maybe']}.")
    return '\n'.join(lines)


def spacing(root):
    """The same series at wider spacing: every STRIDE-th capture (the measured mean gap x STRIDE) over the windows that give 4 or more captures."""
    gap = mean_gap(root)
    tab = defaultdict(Counter)
    for name, (frames, truth, source) in labelled_series(root).items():
        n = len(frames)
        for stride in (1, 2, 3, 4):
            for m in range(4, 9):
                for start in range(0, n):
                    idx = [start + stride * j for j in range(m)]
                    if idx[-1] >= n:
                        continue
                    if stride == 1 and m not in (4, 6, 8):
                        continue
                    for cell, colour in truth.items():
                        tab[(stride, m)][outcome(shock_colour.read_series([frames[i] for i in idx], cell), colour)] += 1
    lines = [f'Measured gaps between neighbouring captures (file times): mean {gap:.2f} s, '
             + '; '.join(f'{n} {min(g):.2f}-{max(g):.2f}' for n, g in capture_gaps(root).items()), '',
             '| spacing | captures | readings | right | no answer | WRONG |', '|---|---|---|---|---|---|']
    for (stride, m), c in sorted(tab.items()):
        lines.append(f"| {gap * stride:.1f} s | {m} | {sum(c.values())} | {c['right']} | {c['no answer']} | {c['WRONG']} |")
    lines += ['', 'Is the cell shocked, at wider spacing (every STRIDE-th capture of the 8-capture series, all start offsets):', '',
              '| spacing | captures | shocked cells | proven | maybe | missed (plain) | plain cells | read shocked | read maybe |', '|---|---|---|---|---|---|---|---|---|']
    for stride, m in ((1, 8), (1, 6), (1, 4), (2, 4)):
        t = Counter()
        for name, (frames, truth, source) in labelled_series(root).items():
            if len(frames) != 8:
                continue
            for start in range(stride):
                idx = [start + stride * j for j in range(m)]
                if idx[-1] >= 8:
                    continue
                for cell, look in shock_colour.look_series([frames[i] for i in idx]).items():
                    t[('s_' if cell in truth else 'p_') + look['state']] += 1
        shocked = t['s_shocked'] + t['s_maybe'] + t['s_plain']
        plain = t['p_shocked'] + t['p_maybe'] + t['p_plain']
        lines.append(f"| {gap * stride:.1f} s | {m} | {shocked} | {t['s_shocked']} | {t['s_maybe']} | {t['s_plain']} | {plain} | {t['p_shocked']} | {t['p_maybe']} |")
    return '\n'.join(lines)


def main(argv):
    root = shots()
    if root is None:
        print('The recordings (free-1218, pot-1217) are not on this machine.', file=sys.stderr)
        return 2
    mode = argv[0] if argv else '--table'
    print({'--table': render_table, '--single': single, '--counts': counts, '--spacing': spacing}.get(mode, render_table)(root))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
