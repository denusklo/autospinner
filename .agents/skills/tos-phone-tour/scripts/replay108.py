"""Work order 108 (issues #10, #9, #40): replay EVERY recorded real send of a board with a GO and/or an END mark through today's real send path.

Dry: no device, no adb. The recordings of the main folder (phone/screenshots) are read only. One SEND is one run of `drag.py` on one reference capture and ONE live gate capture (the gate of
a real send judges exactly two captures: the reference, then the capture right before the touch). The path is the real one (work order 104 harness, `replay104`): `drag.execute_plan`
with its own PreTouch and the REAL `drag.send_once` up to the first touch-down packet (the board comparison of two captures, the veto, the capture age with an injected clock). "accepted"
means: the real send path would have written the touch-down. The injected clock counts 0.3 s per capture and nothing for the veto, so the capture-age limit (3.0 s) is not proven here.

A send is listed when `marks.analyse` finds a GO tag or an END mark on its reference (the list is built from every actions.log of the main folder: 845 gate lines with reference,
plan and kept live capture on 2026-12-20). The log line of the real send says how it ended (`exit=N`) and whether the commander's exception wrapper played it ("exception move" lines).

    python replay108.py                  the table: one line per send (time, run, reference, plan, live capture, then: exit and exception, now)
    python replay108.py --special-cells DIR   use the special_cells.py / marks.py of DIR (a copy of master): the same table "before"
    python replay108.py --planning       the PLANNING side of the tools (turn.mark_info, turn.ordinary) on the reference capture of every send
    python replay108.py --veto           the veto of the TOOLS (spin.sh: spin_one.veto, turn.py: veto) on the real pair planning capture / capture before the touch: the exact comparison of master
                                         against marked_board.check (this tree)

Importable: `sends()`, `run(send, ...)`, `Send`.
"""
from collections import namedtuple
import os
from pathlib import Path
import re
import sys
import tempfile
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
for _i, _a in enumerate(sys.argv):
    if _a == '--special-cells' and _i + 1 < len(sys.argv):   # the modules of another tree (master) BEFORE the others import the ones of this tree
        sys.path.insert(0, sys.argv[_i + 1])
import marks  # noqa: E402
import special_cells  # noqa: E402
import replay93  # noqa: E402

SHOTS = replay93.SHOTS
Send = namedtuple('Send', 'time run ref plan live exit exception go end')   # exit: the exit code of the real send (None: not in the log); exception: True when the commander's wrapper played it; live: None = no live capture was kept (judged on the reference alone: the preflight)
# A plan that the commander copied from another run folder (the log names the file, the folder does not hold it): (run, plan name) -> folder of the plan
PLAN_FOLDERS = {('gods-night/b', 'w4h.plan'): 'arena-1216/b1'}


def use_main_store():
    """The classifier AND the review store of the main folder (a builder worktree has neither)."""
    replay93.use_main_classifier()
    import known_states
    known_states.REVIEW = replay93.REVIEW


def sends(limit=None, runs=None):
    """Every send with a reference, a plan and a kept live capture, whose reference shows a GO tag or an END mark (marks.analyse): a list of Send, in log order. RUNS: only these run folders (relative names)."""
    out, seen = [], set()
    for log in sorted(SHOTS.rglob('actions.log')):
        run = log.parent
        if 'skill-task-20261203' in run.parts or (runs is not None and run.relative_to(SHOTS).as_posix() not in runs):
            continue
        lines = log.read_text(encoding='utf-8', errors='replace').splitlines()
        for i, line in enumerate(lines):
            m = re.match(r'(\S+) \| (drag-gate-\d+\.raw) \| (\S+\.ref\.(?:raw|png)) \| (\S+) \| animated', line)
            if not m:
                continue
            plan_dir = SHOTS / PLAN_FOLDERS.get((run.relative_to(SHOTS).as_posix(), m[4]), run.relative_to(SHOTS).as_posix())
            if not (run / m[3]).is_file() or not (plan_dir / m[4]).is_file():
                continue
            live = m[2] if (run / m[2]).is_file() else None
            key = (str(run), m[2], m[3], m[4])
            if key in seen:
                continue
            seen.add(key)
            try:
                found = marks.analyse(replay93.frame_of(run / m[3]))
            except (ValueError, OSError, AttributeError):
                continue
            if not (found.go or found.end):
                continue
            code, exception = None, False
            for later in lines[i + 1:i + 40]:
                if re.match(r'\S+ \| drag-gate-\d+\.raw \| \S+\.ref\.', later):
                    break   # the next attempt
                if '| exception move |' in later:
                    exception = True
                done = re.match(r'\S+ \| ' + re.escape(m[2]) + r' \| exit=(\d)', later)
                if done:
                    code = int(done[1])
                    break
            out.append(Send(m[1][:19], run.relative_to(SHOTS).as_posix(), m[3], m[4], live, code, exception, found.go, found.end))
    return out[:limit] if limit else out


def run(send, plan_text=None, live_frame=None, ref_frame=None, compare=True):
    """('accepted' | refusal text, stage) of one send through the real send path. A changed PLAN_TEXT, LIVE_FRAME or REF_FRAME is a negative test; COMPARE=False leaves the
    board comparison of send_once out (the gate alone judges)."""
    import cv2
    import drag
    import overlay_read
    import replay104
    folder = SHOTS / send.run
    plan_dir = SHOTS / PLAN_FOLDERS.get((send.run, send.plan), send.run)
    text = plan_text if plan_text is not None else (plan_dir / send.plan).read_text(encoding='utf-8-sig', errors='replace')
    frame = live_frame if live_frame is not None else (replay93.frame_of(folder / send.live) if send.live else None)
    verdicts = []
    clock = replay104.Clock()
    real_send_once = replay104.make_real_send_once(clock, verdicts)

    def stub_send_once(adb, path, reference, gate, attempt, animated=(), log=print, frame_veto=None, ignore=(), **_):
        try:
            if frame is None:   # no live capture was kept: the preflight (the reference) is all that can be judged
                verdicts.append(('-', 'preflight only: accepted'))
            elif compare:
                real_send_once(adb, path, reference, gate, send.live, frame, animated, log, frame_veto, ignore)
            else:
                if frame_veto is not None:
                    frame_veto(frame)
                verdicts.append((send.live, 'ok'))
        except drag.GuardRefusal as refusal:
            verdicts.append((send.live, str(refusal)))
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        plan = tmp / send.plan
        plan.write_text(text, encoding='utf-8')
        if ref_frame is not None:
            ref_path = tmp / 'ref.raw'
            ref_path.write_bytes(cv2.cvtColor(ref_frame, cv2.COLOR_BGR2RGB).tobytes())
        else:
            ref_path = folder / send.ref
        path = drag.route(text)
        reference = drag.read_board(ref_path)
        with patch.object(drag, 'send_once', stub_send_once), patch.object(drag, 'touch_route_fits_move_time'), patch.object(overlay_read, 'cascade_fast', clock.counting(overlay_read.cascade_fast, replay104.BOARD_COST_S)), \
                patch('sys.stderr'), patch('sys.stdout'):
            drag.execute_plan(('no-device',), tmp, ref_path, plan, path, reference)
        log = (tmp / 'actions.log').read_text(encoding='utf-8')
    if verdicts:
        verdict = verdicts[0][1]
        return ('accepted' if verdict == 'ok' else verdict), 'live' if frame is not None else 'preflight'
    m = re.search(r'exit=1 \| Refused before touch\. (.*?) Inspect the phone', log, re.S)
    return (m[1] if m else log.splitlines()[-1]), 'reference'


FREE = None   # the free stage recordings of 2026-12-18 (召喚師自設關卡, preview): free-1218/b_goend (team 1-30, eye badges), b_goend28 (1-28, butterfly), b_goend29 (1-29, plain), 8 captures 0.25 s apart each
FREE_SETS = {'b_goend': {(0, 0): 'g', (5, 4): 'l'}, 'b_goend28': {(0, 0): 'h', (5, 4): 'h'}, 'b_goend29': {(0, 0): 'f', (5, 4): 'g'}}   # the letters under GO 0,0 and END 5,4 (free-1218/LABELS.md, section b)


def free_frames(name):
    """The 8 captures of a free-stage set as 540x1170 frames (the png files are 1080x2340)."""
    import cv2
    return [cv2.resize(cv2.imread(str(SHOTS / 'free-1218' / name / f's{i}.png')), (540, 1170), interpolation=cv2.INTER_AREA) for i in range(1, 9)]


def free_plan(frame, overrides):
    """(plan text, route) of a synthetic plan on a free-stage capture: the board is read by the hue vote, else the symbol (OVERRIDES {cell: letter} replaces cells: GO, END and any wrong letter of a
    negative test); the route runs along the top row and down the right column from GO 0,0 to END 5,4. A plan of this kind has no solver lines: only the gate reads it."""
    import symbol_runes
    names = {'w': 'Water', 'f': 'Fire', 'g': 'Wood', 'l': 'Light', 'd': 'Dark', 'h': 'Heart'}
    rows = []
    for y in range(5):
        row = []
        for x in range(6):
            if (x, y) in overrides:
                row.append(names[overrides[(x, y)]])
                continue
            colour = marks.read_cell(frame, x, y)[0] or symbol_runes.read_symbol(frame, x, y)[0]
            row.append(colour or 'Water')
        rows.append(row)
    route = [(x, 0) for x in range(6)] + [(5, y) for y in range(1, 5)]
    text = ''.join(f'[TOS] BOARD_ROW{y}=' + ','.join(rows[y]) + '\n' for y in range(5)) + '[TOS] PATH=' + ' '.join(f'{x},{y}' for x, y in route) + '\n[TOS] DRY_RUN=1\n'
    return text, route


def free_gate(name, overrides=None, first=0, second=1):
    """'ok' or the refusal text of the REAL gate (PreTouch preflight on capture FIRST, veto on capture SECOND) of a free-stage set with the right letters under GO and END (OVERRIDES changes some)."""
    import cv2
    frames = free_frames(name)
    text, route = free_plan(frames[first], {**FREE_SETS[name], **(overrides or {})})
    with tempfile.TemporaryDirectory() as tmp:
        ref = Path(tmp) / 'ref.raw'
        ref.write_bytes(cv2.cvtColor(frames[first], cv2.COLOR_BGR2RGB).tobytes())
        pre = special_cells.PreTouch(ref, review=replay93.REVIEW, inspector=special_cells.inspect, badger=special_cells.badges_of, route=route, plan_text=text)
        try:
            pre.preflight()
            pre.veto(frames[second])
        except special_cells.Refused as refused:
            return str(refused)
    return 'ok'


def tool_veto(send):
    """(exact, masked) for a send with a kept live capture: EXACT is True when the veto of master (np.array_equal of the two boards) would pass; MASKED is None when marked_board.check passes, else
    its refusal (the planning capture is the reference of the send, the route is the plan's: first cell GO, last cell END; the colours under the marks are read on the planning capture as turn.mark_info does)."""
    import numpy as np
    import drag
    import marked_board
    folder = SHOTS / send.run
    plan_dir = SHOTS / PLAN_FOLDERS.get((send.run, send.plan), send.run)
    text = (plan_dir / send.plan).read_text(encoding='utf-8-sig', errors='replace')
    route = replay93.route_of(text)
    go, end = route[0], route[-1]
    planning, live = replay93.frame_of(folder / send.ref), replay93.frame_of(folder / send.live)
    letters = special_cells.plan_letters(text)
    names = {'w': 'Water', 'f': 'Fire', 'g': 'Wood', 'l': 'Light', 'd': 'Dark', 'h': 'Heart'}
    labels = [names[letters[(x, y)]] for y in range(5) for x in range(6)] if letters else None
    exempt = {c: n for c, n in ((go, marked_board.colour_under(planning, 'go', go)), (end, marked_board.colour_under(planning, 'end', end))) if n}
    return bool(np.array_equal(drag.board(planning), drag.board(live))), marked_board.check(drag.board(planning), live, (go, end), exempt, labels)


def planning_check(send):
    """'ok' or the reason of the stop of the PLANNING side of the tools (spin.sh: spin_one, turn.py) on the reference capture of a send: the marks over the capture (turn.mark_info), the kinds of the board, and
    turn.ordinary with the colours under the marks exempt and the spill of the burst and the sparks masked, against the colours of the plan's board (BOARD_ROW)."""
    import drag
    import turn
    folder = SHOTS / send.run
    plan_dir = SHOTS / PLAN_FOLDERS.get((send.run, send.plan), send.run)
    letters = special_cells.plan_letters((plan_dir / send.plan).read_text(encoding='utf-8-sig', errors='replace'))
    if not letters:
        return 'not judged: the plan has no BOARD_ROW lines'
    names = {'w': 'Water', 'f': 'Fire', 'g': 'Wood', 'l': 'Light', 'd': 'Dark', 'h': 'Heart'}
    labels = [names[letters[(x, y)]] for y in range(5) for x in range(6)]
    frame = replay93.frame_of(folder / send.ref)
    try:
        marked = turn.mark_info(frame, [], more=lambda: [frame])
        info, info_lines, info_kinds = turn.info_marks(frame)
        enhanced, _ = turn.enhanced_marks(frame)
        frozen, _ = turn.frozen_marks(frame)
        shielded, _ = turn.shield_marks(frame)
        turn.ordinary(drag.board(frame), labels, turn.atlas(), {**marked['exempt'], **enhanced, **frozen, **shielded}, soft=info_kinds, spill=turn.spill_of(marked))
    except turn.Stop as stop:
        return 'STOP ' + str(stop)[:200]
    return 'ok'


def table(rows=None):
    use_main_store()
    out = []
    for send in rows or sends():
        try:
            text, stage = run(send)
        except (ValueError, OSError) as error:
            text, stage = f'replay error: {error}', 'error'
        out.append((send, text, stage))
    return out


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--special-cells', metavar='DIR', help='use the special_cells.py and marks.py of DIR (a copy of master)')
    parser.add_argument('--only', metavar='TEXT', help='only the sends whose run/reference contains TEXT')
    parser.add_argument('--planning', action='store_true', help='the planning side of the tools (turn.mark_info and turn.ordinary) on the reference capture of every send')
    parser.add_argument('--veto', action='store_true', help='the veto of spin.sh and turn.py on the real pairs: exact (master) against marked_board.check')
    parser.add_argument('--part', metavar='I/N', help='part I of N of the list (every N-th send from I): each part stays under 3 minutes')
    options = parser.parse_args()
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if SHOTS is None:
        sys.exit('The recordings of the main folder are not on this machine.')
    rows = [s for s in sends() if not options.only or options.only in f'{s.run}/{s.ref}']
    if options.part:
        i, n = map(int, options.part.split('/'))
        rows = rows[i::n]
    if options.planning:
        use_main_store()
        for send in rows:
            print(' | '.join(str(c) for c in (send.time, send.run, send.ref, 'planning: ' + planning_check(send))))
        sys.exit(0)
    if options.veto:
        passed = 0
        pairs = [send for send in rows if send.live]
        for send in pairs:
            exact, masked = tool_veto(send)
            passed += masked is None
            print(' | '.join(str(c) for c in (send.time, send.run, send.ref, f'exact veto (master): {"pass" if exact else "REFUSE"}', f'masked veto: {"pass" if masked is None else "REFUSE: " + masked[:160]}')))
        print(f'{passed} of {len(pairs)} real pairs pass the masked veto (the exact veto of master passes none of them unless the line above says pass)')
        sys.exit(0)
    for send, text, stage in table(rows):
        print(' | '.join(str(c) for c in (send.time, send.run, send.ref, send.plan, f'real exit={send.exit}', 'exception' if send.exception else '-', stage, text[:300])))
