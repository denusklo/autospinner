"""Work order 110 (issues #10, #9, #40): the PLANNING side of the tools on every recorded GO/END reference, through the real tool and a fake phone.

Order 108 replayed the last check (the veto) and the gate of `drag.py`. This replays the step before: `spin_one.run` (what `spin.sh` runs) against the fake phone of `fake_device.py`:
the real capture path, the real reader and solver, `turn.mark_info` (GO, END and the colours under them), the `ordinary()` check of every cell, `check_marked_plan`, the veto of the
tool on the next capture and the real guarded send up to the first touch-down packet (the touch stream is a recorder, no device, no adb). A case is one reference capture:

  planned   the tool would have written the touch-down (it planned a route from GO to END and every check passed);
  veto      it planned, then the veto or the gate before the touch refused the next capture (text);
  STOP      the planning stopped (turn.Stop, text): no plan, no touch.

A case with no kept next capture (a reference that has no live pair) runs with `--dry`: planned = the plan is made and checked, nothing is sent.
`wrong` is the dangerous direction: the plan names another colour than the TRUTH at a cell (truth: the typed plan of the recorded send, which the commander read from the picture; for the free
stage: the letters under GO and END of free-1218/LABELS.md). A wrong plan is never acceptable: the table prints it as `WRONG` and exits 2.

    python replay110.py                      the table (all cases; one case takes 4 to 20 s)
    python replay110.py --part I/N           every N-th case from I (each part stays under 3 minutes with N = 6)
    python replay110.py --only TEXT          only cases whose name contains TEXT
    python replay110.py --special-cells DIR  the modules of another tree (a copy of master): the same table "before"
    python replay110.py --list               the cases only
    python replay110.py --ordinary [--part I/N]  the ordinary boards (no marks): the same output on master and on this tree is the proof that nothing changed without marks

Importable: `cases()`, `run_case(case)`, `Case`, `Result`.
"""
from collections import namedtuple
import contextlib
import io
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
for _i, _a in enumerate(sys.argv):
    if _a == '--special-cells' and _i + 1 < len(sys.argv):   # the modules of another tree (master) BEFORE the others import the ones of this tree
        sys.path.insert(0, sys.argv[_i + 1])
import replay93  # noqa: E402
import replay108  # noqa: E402

SHOTS = replay93.SHOTS
NAMES = {'w': 'Water', 'f': 'Fire', 'g': 'Wood', 'l': 'Light', 'd': 'Dark', 'h': 'Heart'}
Case = namedtuple('Case', 'name group pre gate truth')   # pre: planning captures in the order the tool takes them (the last one repeats); gate: the capture before the touch (None: dry); truth: {cell: letter}
Result = namedtuple('Result', 'kind text letters wrong doubt path')


# The typed plan of a recorded send is the truth, except where the commander's next attempt shows that the plan had a typo (REPORT work order 108: arena 12-16 b1 w4 typed Light at the END cell, the rune is a Heart: the next attempt a16b1w4 passes with Heart)
TRUTH_FIX = {('arena-1216/b1', 'w4.log'): {(0, 4): 'h'}}


def _send_cases(runs=None):
    out = []
    for send in replay108.sends(runs=runs):
        folder = SHOTS / send.run
        plan_dir = SHOTS / replay108.PLAN_FOLDERS.get((send.run, send.plan), send.run)
        import special_cells
        letters = special_cells.plan_letters((plan_dir / send.plan).read_text(encoding='utf-8-sig', errors='replace')) or {}
        if (send.run, send.plan) in TRUTH_FIX:
            letters = {**letters, **TRUTH_FIX[(send.run, send.plan)]}
        out.append(Case(f'{send.run}/{send.ref.split(".")[0]}@{send.time[5:16]}', 'send', [folder / send.ref], (folder / send.live) if send.live else None, dict(letters)))
    return out


def _free_cases():
    """The three free-stage sets of 2026-12-18 (8 captures 0.25 s apart each): four cases per set, the planning captures i..i+3 and the capture i+4 before the touch. Truth: the two cells under GO and END only."""
    out = []
    for name, under in replay108.FREE_SETS.items():
        frames = [SHOTS / 'free-1218' / name / f's{i}.png' for i in range(1, 9)]
        for i in range(4):
            out.append(Case(f'free-1218/{name}#{i + 1}', 'free', frames[i:i + 4], frames[i + 4], dict(under)))
    return out


def cases(runs=None):
    """Every case; RUNS (a set of run folders, relative names such as `gods-night/b`) limits the sends to those folders (the scan of all 76 references takes 45 s) and leaves out the free-stage cases."""
    if SHOTS is None:
        return []
    return _send_cases(runs) if runs is not None else _send_cases() + _free_cases()


def ordinary_cases(step=18):
    """ORDINARY boards (no GO tag, no END mark, no bracket): every STEP-th (reference, plan) pair with a kept live capture of all run folders of the main folder, as replay107.ordinary lists them. They are the
    check that a board without marks is planned and stopped exactly as before (`python replay110.py --ordinary I/N`, once on master and once on this tree)."""
    boards = []
    for log in sorted(SHOTS.rglob('actions.log')):
        run = log.parent
        if 'skill-task-20261203' in run.parts:
            continue
        seen = set()
        for line in log.read_text(encoding='utf-8', errors='replace').splitlines():
            m = re.match(r'\S+ \| (drag-gate-\d+\.raw) \| (\S+\.ref\.(?:raw|png)) \| (\S+\.(?:plan|log)) \| animated', line)
            if m and (m[2], m[3]) not in seen and all((run / name).is_file() for name in m.groups()):
                seen.add((m[2], m[3]))
                boards.append((run, m[2], m[1]))
    return [Case(f'{run.relative_to(SHOTS).as_posix()}/{ref.split(".")[0]}', 'ordinary', [run / ref], run / live, {}) for run, ref, live in boards[::step]]


def _plan_letters(text):
    import special_cells
    return special_cells.plan_letters(text) or {}


def run_case(case, options=(), states=1000000):
    """Result of one case through spin_one.run (dry when the case has no gate capture)."""
    import fake_device
    import spin_one
    import turn
    import wave_change
    scene = fake_device.Scene(case.name, pre=[str(p) for p in case.pre], gate=str(case.gate) if case.gate else None, post=None)
    dev = fake_device.FakeDevice([scene], advance_on_drag=False)
    flags = ['--search-ms=0', f'--search-states={states}', *options] + ([] if case.gate else ['--dry'])
    out, err = io.StringIO(), io.StringIO()
    kind, text = 'planned', ''
    with tempfile.TemporaryDirectory(dir=os.environ.get('TEMP')) as tmp:
        tmp = Path(tmp)
        if hasattr(wave_change, 'mark_read'):
            wave_change.mark_read(tmp, 'replay')   # work order 118: the first wave of an arena recording counts as read here: this table is about the planning and the gate, not about the read step
        with dev.installed(), fake_device.environment('FAKE0001'), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = spin_one.run(tmp, 'x', flags)
                if code:
                    kind = 'veto'
            except fake_device.RecordingEnded as error:
                if not any(d.events for d in dev.drags):
                    kind, text = 'error', str(error)[:200]   # the tool asked for a capture that the case does not have: no touch-down happened
            except (OSError, ValueError, turn.Stop, subprocess.SubprocessError) as error:
                kind, text = 'STOP', str(error)
        log = tmp / 'actions.log'
        if kind == 'veto' and log.is_file():
            m = re.search(r'exit=1 \| Refused before touch\. (.*?)(?: Inspect the phone|$)', log.read_text(encoding='utf-8', errors='replace'), re.S | re.M)
            text = m[1].strip() if m else (err.getvalue() + out.getvalue()).strip().splitlines()[-1:][0] if (err.getvalue() + out.getvalue()).strip() else 'refused'
        elif kind == 'veto':
            text = ((err.getvalue() + out.getvalue()).strip().splitlines() or ['refused'])[-1]
        plan_file = tmp / 'x.log'
        plan_text = plan_file.read_text(encoding='utf-8-sig', errors='replace') if plan_file.is_file() else ''
        letters = _plan_letters(plan_text) if plan_text else {}
    path = re.search(r'^\[TOS\] PATH=(.*)$', plan_text, re.M)
    wrong = sorted(c for c, letter in case.truth.items() if letters and letters.get(c) not in (None, letter))
    if kind == 'planned' and letters and wrong:
        kind = 'WRONG'
    return Result(kind, text, letters, wrong, vote_doubts(case, letters) if letters and case.group != 'ordinary' else [], path[1] if path else '')


def vote_doubts(case, letters):
    """The cells where the plan's colour differs from a second, independent reading of the reference capture: the hue vote (marks.read_cell, 85 percent of the saturated pixels) on the frame with the END
    sparks painted out. Applied to every cell that the vote reads, so also to the cells next to the marks, whose labels come from the reader and the solver. Empty: the readings agree everywhere that the vote reads.
    (It is not a truth for the cells under the marks: for those see `truth`.)"""
    import cv2
    import marks
    frame = replay93.frame_of(case.pre[0])
    if frame.shape[:2] == (2340, 1080):
        frame = cv2.resize(frame, (540, 1170), interpolation=cv2.INTER_AREA)
    end = marks.find_end(frame)
    if end:
        frame, _ = marks.clean_sparks(frame, end)
    out = []
    for (x, y), letter in sorted(letters.items(), key=lambda kv: (kv[0][1], kv[0][0])):
        colour, _ = marks.read_cell(frame, x, y)
        if colour and colour != NAMES[letter]:
            out.append((x, y))
    return out


def cause(case, result):
    """A short cause of a stop or a refusal: the text with the cells and numbers cut out, and the place of a cell next to a mark."""
    text = re.sub(r'\d+,\d+', 'C', result.text)
    text = re.sub(r'\d+', 'N', text)
    return text[:100]


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--special-cells', metavar='DIR', help='use the modules of DIR (a copy of master)')
    parser.add_argument('--only', metavar='TEXT')
    parser.add_argument('--part', metavar='I/N')
    parser.add_argument('--list', action='store_true')
    parser.add_argument('--ordinary', action='store_true', help='the ordinary boards (no marks) instead of the GO/END cases: every 18th board of the main folder')
    options = parser.parse_args()
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if SHOTS is None:
        sys.exit('The recordings of the main folder are not on this machine.')
    rows = [c for c in (ordinary_cases() if options.ordinary else cases()) if not options.only or options.only in c.name]
    if options.ordinary:   # a board with a mark is a GO/END case of the other table
        import cv2
        import marks
        rows = [c for c in rows if not any(f(replay93.frame_of(c.pre[0]) if replay93.frame_of(c.pre[0]).shape[:2] != (2340, 1080) else cv2.resize(replay93.frame_of(c.pre[0]), (540, 1170))) for f in (marks.find_go, marks.find_end, marks.position_cells))]
    if options.part:
        i, n = map(int, options.part.split('/'))
        rows = rows[i::n]
    if options.list:
        for c in rows:
            print(c.name, c.group, 'gate' if c.gate else 'dry')
        sys.exit(0)
    replay108.use_main_store()
    bad = 0
    for c in rows:
        r = run_case(c)
        bad += r.kind == 'WRONG' or bool(r.doubt)
        rows_text = '/'.join(''.join(r.letters.get((x, y), '?') for x in range(6)) for y in range(5)) if r.letters else ''
        print(' | '.join([c.name, c.group, r.kind, r.text[:260].replace('\n', ' '), ('wrong cells ' + ' '.join(f'{x},{y}' for x, y in r.wrong)) if r.wrong else '',
                          ('vote disagrees at ' + ' '.join(f'{x},{y}' for x, y in r.doubt)) if r.doubt else '', 'plan ' + rows_text, 'path ' + r.path]), flush=True)
    sys.exit(2 if bad else 0)
