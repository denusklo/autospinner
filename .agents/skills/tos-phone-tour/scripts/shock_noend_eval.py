"""Work order 105 (issue #73): the dry planner on the labelled shocked boards, with and without `--no-end-cell`. No device, no adb, read only.

    python shock_noend_eval.py [--markdown] [--series NAME,NAME] [--timeout S] [--max-moves N (default 32)]

For each labelled capture series of `shock_eval.labelled_series` (free-1218: a_water, a_fire, a_wood, a_light, a_dark; pot-1217: w2g3, w2g4, m3) the shocked cells are the true cells of the labels,
played as their labelled colour and given as `--stop-cell` (what `spin_one.shocked_with_series` does). Four option sets, each planned WITHOUT and WITH `--no-end-cell` on the same cells.
Per plan: the route ends on a shocked cell (END), passes through or starts on one (THROUGH), moves, first-batch combos, total combos, first-batch runes, the time and the ABORT line when there is no plan.
The route never touches a shocked cell when END = 0 and THROUGH = 0: a touch is an entry, and the only entry that `--stop-cell` allows is the last one.
"""
import argparse
import re
import subprocess as sp
import sys
import time
from pathlib import Path

import cv2

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / 'phone/tools'))
import shock_eval
import turn

MAX_MOVES = 32   # the route limit of the run (--max-moves N of this tool; review 105: 23 is the limit of the conservative profile)
OPTION_SETS = ('first3', 'firstmax', 'first5', 'first3_no')


def option_set(name, truth):
    """The four option sets of the table; the last one has a first-batch rule: no group of the (first) shocked colour in batch 1."""
    colour = turn.LETTER[next(iter(truth.values()))]
    return {'first3': ['--first-combos=3+'], 'firstmax': ['--first-combos=max'], 'first5': ['--first-combos=5+'],
            'first3_no': ['--first-combos=3+', f'--first-wave-no={colour}']}[name]


def plan(frame, truth, options, no_end, timeout=120):
    """One dry plan: the dict of the result. `no_end` adds --no-end-cell on the shocked cells."""
    cells = '+'.join(f'{x},{y}' for x, y in sorted(truth, key=lambda c: (c[1], c[0])))
    flags = turn.with_info_cells(list(options) + [f'--stop-cell={cells}'] + ([f'--no-end-cell={cells}'] if no_end else []), truth)
    rgba = cv2.cvtColor(cv2.resize(frame, (1080, 2340), interpolation=cv2.INTER_NEAREST), cv2.COLOR_BGR2RGBA).tobytes()
    began = time.monotonic()
    run = sp.run(['node', str(ROOT / 'phone/autospin.js'), '--spin-frame', '--dry', '--raw-board-log', f'--max-moves={MAX_MOVES}', *flags], input=rgba, stdout=sp.PIPE, stderr=sp.STDOUT, timeout=timeout)
    text = run.stdout.decode('utf-8', 'replace')
    out = {'seconds': round(time.monotonic() - began, 1), 'flags': flags}
    abort = re.search(r'^\[TOS\] (ABORT=\S+)', text, re.M)
    solve = re.search(r'^\[TOS\] SOLVE .*$', text, re.M)
    path = re.search(r'^\[TOS\] PATH=(.*)$', text, re.M)
    if abort or not solve or not path:
        out.update(plan=False, reason=abort[1] if abort else 'no PATH line')
        return out
    route = [tuple(map(int, c.split(','))) for c in path[1].split()]
    number = lambda key: int(re.search(rf'\b{key}=(\d+)', solve[0])[1])
    out.update(plan=True, route=route, moves=number('moves'), first=number('first'), combos=number('combos'), runes=number('firstRunes'),
               ends=route[-1] in truth and len(route) > 1, through=sorted(set(route[:-1]) & set(truth)), text=text)
    return out


def usable_frame(frames, truth, timeout):
    """The first capture of the series that the reader accepts (a refused cell such as `Badge?Heart/Fire` stops the plan before the solver on some captures of an eye-badge board: that is
    the reader, not the option). The same capture is used with and without the option."""
    for frame in frames:
        if plan(frame, truth, option_set('first3', truth), False, timeout).get('reason') != 'ABORT=unknown-or-special':
            return frame
    return frames[0]


def table(names=None, timeout=120):
    data = shock_eval.labelled_series(shock_eval.shots())
    rows = []
    for name, (frames, truth, source) in data.items():
        if names and name not in names:
            continue
        frame = usable_frame(frames, truth, timeout)
        for key in OPTION_SETS:
            options = option_set(key, truth)
            rows.append({'series': name, 'set': key, 'options': options, 'without': plan(frame, truth, options, False, timeout), 'with': plan(frame, truth, options, True, timeout)})
    return rows


def cell(result):
    if not result['plan']:
        return 'no plan: ' + result['reason']
    return f"{result['moves']} moves, first {result['first']}, combos {result['combos']}, runes {result['runes']}, END {int(result['ends'])}, THROUGH {len(result['through'])}, {result['seconds']} s"


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--markdown', action='store_true')
    parser.add_argument('--series')
    parser.add_argument('--timeout', type=int, default=120)
    parser.add_argument('--max-moves', type=int, default=32)
    args = parser.parse_args()
    global MAX_MOVES
    MAX_MOVES = args.max_moves
    rows = table(args.series.split(',') if args.series else None, args.timeout)
    ends = {k: sum(1 for r in rows if r[k]['plan'] and r[k]['ends']) for k in ('without', 'with')}
    through = {k: sum(1 for r in rows if r[k]['plan'] and r[k]['through']) for k in ('without', 'with')}
    plans = {k: sum(1 for r in rows if r[k]['plan']) for k in ('without', 'with')}
    if args.markdown:
        print('| series | option set | without --no-end-cell | with --no-end-cell |\n|---|---|---|---|')
    for r in rows:
        if args.markdown:
            print(f"| {r['series']} | `{' '.join(r['options'])}` | {cell(r['without'])} | {cell(r['with'])} |")
        else:
            print(r['series'], r['set'], '| without:', cell(r['without']), '| with:', cell(r['with']))
    print(f"plans {plans}; routes that END on a shocked cell {ends}; routes that pass through one {through}; of {len(rows)} option sets")
    return 0


if __name__ == '__main__':
    sys.exit(main())
