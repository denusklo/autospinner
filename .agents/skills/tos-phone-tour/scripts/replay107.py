"""Work order 107 (issue #8): replay every recorded real send of 為歌姬獻上喝采 地獄級 W1 (yellow position brackets at 0,4 and 5,4) through today's gate.

Dry: no device, no adb. The recordings of the main folder (phone/screenshots/gods-night/b) are read only. One ATTEMPT is one run of `drag.py` on one reference capture and ONE live gate
capture (the gate of a real send judges exactly two captures: the reference, then the capture right before the touch); a send of the log has several attempts (the pulse of the
brackets refused the first ones). The path is the real one (work order 104 `replay104.replay`): `drag.execute_plan` with its own PreTouch and the REAL `drag.send_once` up to the first
touch-down packet, with an injected clock. "accepted" means: the real send path would have written the touch-down. The injected clock counts only 0.3 s for a capture and nothing for the veto,
so the capture-age limit (3.0 s) is NOT proven by this replay for W1: the review measured it with the real clock and a capture of 0.55 s: capture age 0.98 to 1.03 s (decode, compare and veto 0.44 to 0.48 s).

    python replay107.py                         the table of the W1 attempts: one line per attempt (move, reference, live capture, result)
    python replay107.py --ordinary [I/N]        gate result and notes of ordinary recorded boards (no brackets), part I of N (every 18th board of the main folder, 3 s per board)
    python replay107.py --special-cells DIR     use the special_cells.py of DIR (a copy of master) instead of this tree: the same table "before"

Importable: `attempts()`, `run(attempt, ...)`, `Attempt`.
"""
from collections import namedtuple
import os
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
if '--special-cells' in sys.argv:   # the module of another tree (master) BEFORE replay93 imports the one of this tree
    sys.path.insert(0, sys.argv[sys.argv.index('--special-cells') + 1])
import special_cells  # noqa: E402
import replay93  # noqa: E402

SHOTS = replay93.SHOTS
B = SHOTS / 'gods-night' / 'b' if SHOTS else None
W1_MOVES = ('m90', 'm110', 'm130', 'm150', 'm170', 'm190', 'm210')
Attempt = namedtuple('Attempt', 'time move ref live')   # live: the file name of the kept gate capture, or None (the log names it, the run did not keep it)


def attempts():
    """The attempts of the seven sends in actions.log: (time, move, reference, live capture or None). Attempts on a png reference (before the review store had the answer) are left out."""
    out = []
    for line in (B / 'actions.log').read_text(encoding='utf-8', errors='replace').splitlines():
        m = re.match(r'(\S+) \| (drag-gate-\d+\.raw) \| (cd\d+b?\.ref\.raw) \| (m\d+)\.plan \|', line)
        if m and m[4] in W1_MOVES:
            out.append(Attempt(m[1][:19], m[4], m[3], m[2] if (B / m[2]).is_file() else None))
    return out


def use_main_store():
    """The classifier AND the review store of the main folder (a builder worktree has neither); the default review folder of known_states is the one of the tree."""
    replay93.use_main_classifier()
    import known_states
    known_states.REVIEW = replay93.REVIEW


def run(attempt, plan_text=None, live_frame=None, ref_frame=None, compare=True):
    """('accepted' | refusal text, stage) of one attempt through the real send path. A changed PLAN_TEXT, LIVE_FRAME or REF_FRAME is a negative test.
    COMPARE=False leaves the board comparison of send_once out: only the gate (preflight and veto) judges.
    An attempt without a kept live capture is judged on its reference alone (the preflight)."""
    import replay104
    frames = None
    if live_frame is not None:
        frames = [('live', live_frame)]
    elif attempt.live is None:
        first, _, _ = replay93.gate('gods-night/b', attempt.move, attempt.ref, ()) if plan_text is None else (None, None, None)
        return ('preflight only: ' + ('accepted' if first == 'ok' else first)), 'preflight'
    result = replay104.replay(attempt.move, None, lives=[attempt.live] if frames is None else None, ref=attempt.ref, plan_text=plan_text, frames=frames, ref_frame=ref_frame, compare=compare)
    if result.stage == 'gate':
        return result.reason, 'gate'
    verdict = result.verdicts[0][1]
    return ('accepted' if verdict == 'ok' else verdict), 'live'


def table(rows=None):
    use_main_store()
    out = []
    for attempt in rows or attempts():
        text, stage = run(attempt)
        out.append((attempt.time, attempt.move, attempt.ref, attempt.live or '-', stage, text))
    return out


def ordinary(part, total, step=18):
    """Gate result and notes for ORDINARY boards (no bracket on the reference): every STEP-th board with a plan, a reference and a kept live capture of ALL run folders of the main folder (sorted by
    folder and log order; a board is one (reference, plan) pair), part PART of TOTAL of that list. Returns (number of boards in the list, rows)."""
    import marks
    use_main_store()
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
                boards.append((run.relative_to(SHOTS).as_posix(), m[2], m[3], m[1]))
    boards = boards[::step]
    rows = []
    for run, ref, plan, live in boards[part::total]:
        try:
            if marks.position_cells(replay93.frame_of(SHOTS / run / ref)):
                continue
            first, lives, pre = replay93.gate(run, plan.rsplit('.', 1)[0], ref, [live], plan=plan)
        except (ValueError, OSError) as error:
            rows.append((run, ref, plan, 'unreadable', str(error)[:80], 0, ''))
            continue
        rows.append((run, ref, plan, first[:150], lives[0][:150], len(pre.notes), '|'.join(sorted(n[:50] for n in pre.notes))))
    return len(boards), rows


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--ordinary', metavar='I/N', nargs='?', const='0/1', help='the gate result and notes of ordinary boards, part I of N')
    parser.add_argument('--special-cells', metavar='DIR', help='use the special_cells.py of DIR (a copy of master)')
    options = parser.parse_args()
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')   # the notes hold Chinese text
    if SHOTS is None:
        sys.exit('The recordings of the main folder are not on this machine.')
    if options.ordinary:
        part, total = map(int, options.ordinary.split('/'))
        n, rows = ordinary(part, total)
        print(f'{n} ordinary boards with a kept live capture; part {part}/{total}: {len(rows)}')
        for row in rows:
            print(' | '.join(str(c) for c in row))
    else:
        for row in table():
            print(' | '.join(str(c)[:300] for c in row))
