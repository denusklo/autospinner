"""Work order 127 (issues #3, #12, #6, #16, #79): the recorded cases of "cells the route keeps out of" through the real tools and a fake phone. No device, no adb.

Every case is one recorded reference capture (and, where the recording kept it, the capture before the touch). It runs through `spin_one.run` (what `spin.sh` runs) or `turn.main` (the fast loop)
against the fake phone of `fake_device.py`: the real capture path, reader, solver, the checks of the tool, its veto on the next capture and the guarded send up to the first touch-down packet
(the touch stream is a recorder). The result of a case:

  planned   the tool would have written the touch-down (for a case without a kept next capture: the plan is made and checked, `--dry`);
  veto      it planned, then the veto or the gate refused the next capture (text);
  STOP      the planning stopped (text): no plan, no touch;
  WRONG     the plan names another colour than the truth at a cell, or the route enters a cell that it must keep out of. Never acceptable: exit 2.

    python replay127.py                       every table
    python replay127.py --group sticky|shock|slash|lock|glass|gates|sign|dark
    python replay127.py --only TEXT           cases whose name contains TEXT
    python replay127.py --special-cells DIR   the modules of another tree (a copy of master): the table "before". Options that master does not know (--sticky, turn.py --shocked-series)
                                              are left out there, and the line says so.
    python replay127.py --list

Groups: sticky (arena-1214 b4w5 and b5w5, relic-run of 2026-12-09), shock (arena-1214 a15b1w3 and a15b2w3 through turn.py; the labelled series of free-1218 and pot-1217), slash (消水禁咒:
preset-run/s4 p2a and p2b, and the board of work order 44, arena-t1 r-u1), lock (arena-t1 v2-now: 8 locked Wood), glass (the 7 GO/END references on a glass rune of order 110), gates (the gate of drag.py on the recorded hand plans: FIRST_WAVE_NO alone, the 淨化印記 mark under a
no-entry sign), dark (the shock look limits on the recorded Dark samples: a measurement, no tool run).
Importable: `cases()`, `run_spin(case)`, `run_turn(case)`, `Case`, `Result`.
"""
from collections import namedtuple
import contextlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
BEFORE = False
for _i, _a in enumerate(sys.argv):
    if _a == '--special-cells' and _i + 1 < len(sys.argv):   # the modules of another tree (master) BEFORE the others import the ones of this tree
        sys.path.insert(0, sys.argv[_i + 1])
        BEFORE = True
import replay93  # noqa: E402
import replay108  # noqa: E402
import replay110  # noqa: E402

SHOTS = replay93.SHOTS
NEW_OPTIONS = ('--sticky', '--shocked-series')   # what master does not know
SOLVER_SECONDS = 120   # issue #154: the limit of one search in a replay (turn_replay.py uses the same). The live limit of turn.py is 20 s: on the slow cores of a busy machine the search takes longer, and the run ends with `solver_timeout`
STICKY_DEFENDER = '夸父'   # a name of the entry `sticky` of plans/arena/defenders.json (the defender of arena-1214 b4w5 and b5w5)
Case = namedtuple('Case', 'name group tool pre gate options truth keep_out series', defaults=((),))
Result = namedtuple('Result', 'kind text letters wrong path dropped')


def _letters(path):
    import special_cells
    return dict(special_cells.plan_letters(Path(path).read_text(encoding='utf-8-sig', errors='replace')) or {})


def cases():
    """Every case of the tables (see the module text)."""
    if SHOTS is None:
        return []
    out = []
    cmd = SHOTS / 'arena-1214' / 'cmd'
    for tool in ('spin', 'turn'):   # ---- sticky: the two arena waves (butterfly-badge board; not close to an answered example: the kind comes from --sticky) and the relic board of 2026-12-09 (answered look)
        for name, gate, cells in (('b4w5', 'drag-gate-1797192740404367000.raw', [(0, 2), (3, 3)]), ('b5w5', 'drag-gate-1797193496276238000.raw', [(2, 1), (3, 3)])):
            truth = _letters(cmd / f'{name}.txt')
            out.append(Case(f'arena-1214/cmd/{name} {tool} no option', 'sticky', tool, [cmd / f'{name}.ref.raw'], cmd / gate, [], truth, cells))
            out.append(Case(f'arena-1214/cmd/{name} {tool} --sticky', 'sticky', tool, [cmd / f'{name}.ref.raw'], cmd / gate, ['--sticky'], truth, cells))
            if name == 'b4w5':   # round 2 (review 127, Medium 1): the same wave with the TRUE name of its defender (the entry `sticky` of the defender list), as the next live session types it
                out.append(Case(f'arena-1214/cmd/{name} {tool} --defender {STICKY_DEFENDER} --sticky', 'sticky', tool, [cmd / f'{name}.ref.raw'], cmd / gate, [f'--defender={STICKY_DEFENDER}', '--sticky'], truth, cells))
                out.append(Case(f'arena-1214/cmd/{name} {tool} --defender {STICKY_DEFENDER} no --sticky', 'sticky', tool, [cmd / f'{name}.ref.raw'], cmd / gate, [f'--defender={STICKY_DEFENDER}'], truth, cells))
        relic = SHOTS / 'relic-run'
        for name in ('w2a', 'w2b'):
            out.append(Case(f'relic-run/{name} {tool} no option (answered look)', 'sticky', tool, [relic / f'{name}.ref.raw'], None, [], {(2, 3): 'w', (1, 4): 'h'}, [(2, 3), (1, 4)]))
    for name, cell in (('a15b1w3', (4, 4)), ('a15b2w3', (4, 2))):   # ---- shock: the two arena sends (named cell, colour of the enemy text); the reference is a dim phase, the capture before the touch a bright one
        gate = next(m[1] for line in (cmd / 'actions.log').read_text(encoding='utf-8', errors='replace').splitlines() if (m := re.match(rf'\S+ \| (drag-gate-\d+\.raw) \| {name}\.ref\.raw ', line)))
        flags = [f'--dissolve-later={cell[0]},{cell[1]}', '--first-wave-no=d', '--max-moves=32']
        for tool in ('turn', 'spin'):
            out.append(Case(f'arena-1214/cmd/{name} {tool} reference (dim phase)', 'shock', tool, [cmd / f'{name}.ref.raw'], cmd / gate, flags, {cell: 'd'}, [cell]))
            out.append(Case(f'arena-1214/cmd/{name} {tool} bright capture first', 'shock', tool, [cmd / gate], cmd / gate, flags, {cell: 'd'}, [cell]))
            out.append(Case(f'arena-1214/cmd/{name} {tool} bright capture, then the dim one', 'shock', tool, [cmd / gate], cmd / f'{name}.ref.raw', flags, {cell: 'd'}, [cell]))
    import shock_eval
    truths = {name: cells for name, (_, cells, _) in shock_eval.labelled_series(SHOTS).items()}
    for name, frames in shock_eval.series_files(SHOTS).items():   # ---- shock: the labelled series of order 101 through turn.py --shocked-series
        cells = truths[name]
        truth = {tuple(c): {'Water': 'w', 'Fire': 'f', 'Wood': 'g', 'Light': 'l', 'Dark': 'd', 'Heart': 'h'}[colour] for c, colour in cells.items()}
        out.append(Case(f'series {name} turn --shocked-series ({len(frames)} captures, {len(truth)} shocked)', 'shock', 'turn', [frames[0]], frames[-1], ['--max-moves=32'], truth, list(truth), tuple(frames)))
        # the same series through the shocked path of the loop alone (turn.animated_cells, the solver, the plan check, the picture test on the last capture): the free-stage frames stop in the
        # loop at the screen check (`dialog_or_menu`: the loop does not know the screen of the free stage), so the loop itself cannot show the path on them
        out.append(Case(f'series {name} spin --shocked-series ({len(frames)} captures, {len(truth)} shocked)', 'shock', 'spin', [frames[0]], frames[-1], ['--max-moves=32'], truth, list(truth), tuple(frames)))   # spin.sh on the same series: the same checks
        out.append(Case(f'series {name} path of the loop without the screen check ({len(frames)} captures, {len(truth)} shocked)', 'shock', 'path', [frames[0]], frames[-1], ['--max-moves=32'], truth, list(truth), tuple(frames)))
    s4 = SHOTS / 'preset-run' / 's4'
    # round 2 (review 127, Low): --sticky typed for a board that shows no sticky rune (a board of 消水禁咒): spin.sh stops, no plan
    out.append(Case('preset-run/s4/p2b spin --sticky (no sticky rune on the board)', 'sticky', 'spin', [s4 / 'p2b.ref.raw'], s4 / 'drag-gate-1797174095378377800.raw', ['--sticky'], {}, []))
    for tool in ('spin', 'turn'):   # ---- slash: the two boards of 消水禁咒 (every Water rune under the sign; one of them in the brighter phase)
        out.append(Case(f'preset-run/s4/p2a {tool}', 'slash', tool, [s4 / 'p2a.ref.raw'], s4 / 'drag-gate-1797173863918026800.raw', ['--first-attr-combos=5+'], _letters(s4 / 'p2a.txt'), []))
        out.append(Case(f'preset-run/s4/p2b {tool}', 'slash', tool, [s4 / 'p2b.ref.raw'], s4 / 'drag-gate-1797174095378377800.raw', [], _letters(s4 / 'p2b.txt'), []))
    t1 = SHOTS / 'arena-t1'
    for tool in ('spin', 'turn'):   # ---- the boards of work order 44: 8 Water runes under the sign (r-u1), 8 locked Wood (v2-now); one capture each, no kept capture before the touch
        out.append(Case(f'arena-t1/r-u1 {tool} (sign on every Water rune)', 'slash', tool, [t1 / 'r-u1.png'], None, [], {}, []))
        out.append(Case(f'arena-t1/v2-now {tool} (lock glow on every Wood rune)', 'lock', tool, [t1 / 'v2-now.png'], None, [], {}, []))
    for c in replay110.cases(runs={'gods-night/b', 'yz-1217'}):   # ---- glass: GO/END on a glass rune (order 110, issue #79)
        if any(k in c.name for k in ('cd399', 'm399', 'w3r', 'w3w', 'w3x')):
            for rule in ('keep_one', 'clear_all'):
                out.append(Case(f'{c.name} {rule}', 'glass', 'spin', c.pre, c.gate, [f'--shield-rule={rule}'], c.truth, []))
    return out


def _result(kind, text, plan_text, case, dropped):
    import special_cells
    letters = dict(special_cells.plan_letters(plan_text) or {}) if plan_text else {}
    path = re.search(r'^\[TOS\] PATH=(.*)$', plan_text, re.M)
    route = [tuple(map(int, p.split(','))) for p in path[1].split()] if path else []
    wrong = sorted(c for c, letter in case.truth.items() if letters and letters.get(tuple(c)) not in (None, letter))
    entered = sorted(set(map(tuple, case.keep_out)) & set(route))
    if kind in ('planned', 'veto') and letters and (wrong or entered):
        kind = 'WRONG'
        text = (text + ' ' if text else '') + ('wrong colour at ' + ' '.join(f'{x},{y}' for x, y in wrong) if wrong else '') + (' the route enters ' + ' '.join(f'{x},{y}' for x, y in entered) if entered else '')
    return Result(kind, text, letters, wrong, path[1] if path else '', dropped)


def _options(case):
    dropped = [o for o in case.options if BEFORE and o.split('=')[0] in NEW_OPTIONS]
    return [o for o in case.options if o not in dropped], dropped


def _series(case, tmp):
    """The captures of a series copied into the run folder (the tools want them in THIS run, after the last move): a list of paths."""
    out = []
    for number, frame in enumerate(case.series, 1):
        target = tmp / f'sh{number}{Path(frame).suffix}'
        shutil.copyfile(frame, target)
        out.append(str(target))
    return out


def run_spin(case, states=1000000):
    """Result of one case through spin_one.run (dry when the case has no capture before the touch)."""
    import fake_device
    import spin_one
    import turn
    import wave_change
    options, dropped = _options(case)
    scene = fake_device.Scene(case.name, pre=[str(p) for p in case.pre], gate=str(case.gate) if case.gate else None, post=None)
    dev = fake_device.FakeDevice([scene], advance_on_drag=False, clock=fake_device.FakeClock(wall=time.time()))   # the fake clock starts at the real time: the tools compare it with file times (a series)
    out, err = io.StringIO(), io.StringIO()
    kind, text = 'planned', ''
    with tempfile.TemporaryDirectory(dir=os.environ.get('TEMP')) as tmp:
        tmp = Path(tmp)
        flags = ['--search-ms=0', f'--search-states={states}', *options] + ([] if case.gate else ['--dry'])
        if case.series and not BEFORE:
            flags.append('--shocked-series=' + ','.join(_series(case, tmp)))
        if hasattr(wave_change, 'mark_read'):
            wave_change.mark_read(tmp, 'replay')
        with dev.installed(), fake_device.environment('FAKE0001'), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                if spin_one.run(tmp, 'x', flags):
                    kind = 'veto'
            except fake_device.RecordingEnded as error:
                if not any(d.events for d in dev.drags):
                    kind, text = 'error', str(error)[:200]
            except (OSError, ValueError, turn.Stop, subprocess.SubprocessError) as error:
                kind, text = 'STOP', str(error)
        log = tmp / 'actions.log'
        if kind == 'veto':
            m = re.search(r'exit=1 \| Refused before touch\. (.*?)(?: Inspect the phone|$)', log.read_text(encoding='utf-8', errors='replace'), re.S | re.M) if log.is_file() else None
            text = m[1].strip() if m else ((err.getvalue() + out.getvalue()).strip().splitlines() or ['refused'])[-1]
        plan_file = tmp / 'x.log'
        plan_text = plan_file.read_text(encoding='utf-8-sig', errors='replace') if plan_file.is_file() else ''
        if kind == 'veto' and not plan_text.strip().endswith('(no touch sent)'):
            abort = re.search(r'^\[TOS\] ABORT=.*$', plan_text, re.M)
            kind, text = 'STOP', 'solver: ' + (abort[0] if abort else plan_text.strip().splitlines()[-1] if plan_text.strip() else 'no plan')
    return _result(kind, text, plan_text, case, dropped)


def run_turn(case, states=1000000):
    """Result of one case through turn.main (the fast loop). A recording of the ARENA runs as the next live session runs it: `turn.py RUN --plan PLAN --wave 1 --waves-read --max-turns 1` with a
    copy of plans/arena.json whose waves are `ordinary` (as turn_replay.py makes it; the solver flags of the case are the solver field of the wave), so the arena rules of the loop judge the two
    captures. A case with `--defender=NAME` runs with the name in the place of `--waves-read` (round 2). Every other recording: `turn.py RUN --wave-ref REF --max-turns 1 FLAGS`, the wave reference is the planning capture itself. A case without a capture before the touch cannot be
    played by the loop (it has no dry mode): the planning capture is served again."""
    import cv2
    import fake_device
    import turn
    options, dropped = _options(case)
    gate = case.gate or case.pre[-1]
    scene = fake_device.Scene(case.name, pre=[str(p) for p in case.pre], gate=str(gate), post=None)
    dev = fake_device.FakeDevice([scene], advance_on_drag=False, clock=fake_device.FakeClock(wall=time.time()))
    out, err = io.StringIO(), io.StringIO()
    kind, text, plan_text = 'planned', '', ''
    real_flags = turn.solver_flags
    from unittest.mock import patch
    with tempfile.TemporaryDirectory(dir=os.environ.get('TEMP')) as tmp:
        tmp = Path(tmp)
        ref = tmp / 'wave-ref.png'
        frame = replay93.frame_of(case.pre[0])
        if frame.shape[:2] == (2340, 1080):
            frame = cv2.resize(frame, (540, 1170), interpolation=cv2.INTER_AREA)
        cv2.imwrite(str(ref), frame)
        limits = ['--max-turns', '1', '--min-hp-percent', '1', '--solver-seconds', str(SOLVER_SECONDS)]
        args = [str(tmp), '--wave-ref', str(ref), *limits, *options]
        if 'arena-1214' in Path(case.pre[0]).as_posix():
            import stage_plan
            base = json.loads((HERE.parent / 'plans' / 'arena.json').read_text(encoding='utf-8'))
            base['id'] = 'arena-replay'
            in_plan = {o[2:].partition('=')[0]: o.partition('=')[2] for o in options if o[2:].partition('=')[0] in stage_plan.FLAGS}
            for wave in base['waves']:
                wave['mode'], wave['solver'], wave['min_hp_percent'] = 'ordinary', dict(in_plan), 1
            plan = tmp / 'arena-replay.json'
            plan.write_text(json.dumps(base, ensure_ascii=False, indent=1), encoding='utf-8')
            stage_plan.load(plan)
            read = [] if any(o.startswith('--defender=') for o in options) else ['--waves-read']   # round 2: a case that names the defender runs as `--wave N --defender NAME` (the name is the read of that wave)
            args = [str(tmp), '--plan', str(plan), '--wave', '1', *read, *limits, *[o for o in options if o[2:].partition('=')[0] not in stage_plan.FLAGS]]
        if case.series and not BEFORE:
            args.append('--shocked-series=' + ','.join(_series(case, tmp)))
        with dev.installed(), fake_device.environment('FAKE0001'), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), \
                patch.object(turn, 'solver_flags', lambda *a, **k: real_flags(*a, **k) + ['--search-ms=0', f'--search-states={states}']):
            try:
                turn.main(args)
            except fake_device.RecordingEnded as error:
                if not any(d.events for d in dev.drags):
                    kind, text = 'error', str(error)[:200]
        result = None
        for line in reversed(out.getvalue().splitlines()):
            try:
                result = json.loads(line)
                break
            except ValueError:
                continue
        logs = sorted(tmp.glob('turn-loop-*/turn-001.log'))
        plan_text = logs[0].read_text(encoding='utf-8-sig', errors='replace') if logs else ''
        touched = any(d.events for d in dev.drags)
        if kind != 'error' and not touched:
            reason = str((result or {}).get('reason') or (err.getvalue().strip().splitlines() or ['no result'])[-1])
            kind, text = ('veto' if plan_text.strip().endswith('(no touch sent)') and 'DRY_RUN=1' in plan_text and re.search(r'board_did_not_settle|refused:|changed|Refused|scene|hp_|enemy', reason) else 'STOP'), reason
    return _result(kind, text, plan_text, case, dropped)


def run_path(case, states=1000000):
    """The shocked path of the fast loop on a series, without the screen and scene checks of the loop: turn.animated_cells (the series checks of spin.sh), the solver with its flags, the plan
    check, the picture test on the planning capture and on the last capture of the series (the capture before the touch)."""
    import shock_colour
    import turn
    if not hasattr(turn, 'animated_cells'):
        return Result('STOP', 'this tree has no shocked-series path in the fast loop (turn.py takes no series)', {}, [], '', ['--shocked-series'])
    from types import SimpleNamespace
    kind, text, plan_text = 'planned', '', ''
    with tempfile.TemporaryDirectory(dir=os.environ.get('TEMP')) as tmp:
        tmp = Path(tmp)
        frame = shock_colour.load(case.pre[0])
        a = SimpleNamespace(run_dir=tmp, shocked_series_paths=tuple(_series(case, tmp)), sticky=False)
        try:
            animated = turn.animated_cells(a, frame, [o for o in case.options if not o.startswith('--max-moves=')], tmp)
            flags = animated.solver(turn.solver_flags(animated.flags, 32, 32, False, {}) + ['--search-ms=0', f'--search-states={states}'])
            path, labels = turn.dry(frame, flags, SOLVER_SECONDS, tmp / 'plan.log')
            plan_text = (tmp / 'plan.log').read_text(encoding='utf-8-sig')
            animated.check_plan(frame, path, labels, plan_text)
            try:
                animated.check_live(shock_colour.load(case.gate))
            except turn.Stop as error:
                kind, text = 'veto', str(error)
        except turn.Stop as error:
            kind, text = 'STOP', str(error)
            plan_text = (tmp / 'plan.log').read_text(encoding='utf-8-sig') if (tmp / 'plan.log').is_file() and 'DRY_RUN=1' in (tmp / 'plan.log').read_text(encoding='utf-8-sig') else ''
    return _result(kind, text, plan_text, case, [])


def run_case(case):
    return run_spin(case) if case.tool == 'spin' else run_path(case) if case.tool == 'path' else run_turn(case)


# ------------------------------------------------------------------------------------------------------------------------ the gate of drag.py on the recorded hand plans
def gate_rows():
    """[(name, result)] of the pre-touch gate (special_cells.PreTouch: preflight on the reference, veto on the capture before the touch) on recorded plans:
    the two hand plans of 消水禁咒 (FIRST_WAVE_NO=Water alone: owner decision 1 of 2026-12-22), the same boards with a plan of the tool (--no-solvable=w), and the 淨化印記 boards with
    --allow-kind purify_mark (the mark alone: daji-yizhuan c1; the mark under a no-entry sign: gods-night/b c44-after)."""
    import special_cells
    import turn
    replay93.use_main_classifier()
    rows = []
    s4 = SHOTS / 'preset-run' / 's4'
    for name, live in (('p2a', 'drag-gate-1797173863918026800.raw'), ('p2b', 'drag-gate-1797174095378377800.raw')):
        first, vetoes, _ = replay93.gate('preset-run/s4', name, f'{name}.ref.raw', [live], plan=f'{name}.txt')
        rows.append((f'gate preset-run/s4/{name} hand plan {name}.txt (FIRST_WAVE_NO=Water alone)', first if first != 'ok' else '; '.join(vetoes) if vetoes else 'ok'))
        frame = replay93.frame_of(s4 / f'{name}.ref.raw')
        done = subprocess.run(['node', str(turn.PHONE / 'autospin.js'), '--turn-frame', '--dry', '--raw-board-log', '--search-ms=0', '--search-states=1000000', '--max-moves=30', '--no-solvable=w',
                               '--mark-cells=' + '+'.join(f'{x},{y}:w' for (x, y) in sorted(__import__('marks').find_noentry(frame)))], input=turn.frame_input(frame), stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        text = done.stdout.decode('utf-8', 'replace')
        with tempfile.TemporaryDirectory(dir=os.environ.get('TEMP')) as tmp:
            plan = Path(tmp) / 'tool.plan'
            plan.write_text(text, encoding='utf-8')
            try:
                if 'DRY_RUN=1' not in text:
                    raise ValueError('the solver makes no plan: ' + (re.search(r'^\[TOS\] ABORT=.*$', text, re.M) or [text.strip()[-200:]])[0])
                pre = special_cells.PreTouch(s4 / f'{name}.ref.raw', route=replay93.route_of(text), plan_text=text, review=replay93.REVIEW)
                pre.preflight()
                pre.veto(replay93.frame_of(s4 / live))
                result = 'ok'
            except (special_cells.Refused, TypeError, ValueError) as error:
                result = str(error)
        rows.append((f'gate preset-run/s4/{name} plan of the solver with --no-solvable=w and the cells that find_noentry reads', result))
    for run, ref, plan, cells in (('daji-yizhuan', 'c1.ref.raw', 'c1.txt', None), ('gods-night/b', 'c44-after.png', None, [(3, 0), (4, 0), (2, 2)])):
        frame = replay93.frame_of(SHOTS / run / ref)
        import cv2
        small = cv2.resize(frame, (540, 1170), interpolation=cv2.INTER_AREA) if frame.shape[:2] == (2340, 1080) else frame
        sys.path.insert(0, str(turn.PHONE / 'tools'))
        import state_kinds
        marked = sorted(c for c, k in state_kinds.blocked_cells(small).items() if k == 'purify_mark')
        if plan:
            text = (SHOTS / run / plan).read_text(encoding='utf-8-sig', errors='replace')
            route = replay93.route_of(text)
        else:   # no plan was ever made for this board (it was the owner's finger): the rows that the reader gives without the mark, and a route that touches none of the marked cells
            under = special_cells.under_marks(small) if hasattr(special_cells, 'under_marks') else {}
            special_cells.inspect(small)
            under = special_cells.under_marks(small)
            import marks
            rows_text = [','.join(under.get((x, y)) or marks.base_colour(small, x, y) or 'Light' for x in range(6)) for y in range(5)]
            text = '\n'.join(f'[TOS] BOARD_ROW{y}={row}' for y, row in enumerate(rows_text)) + '\n[TOS] PATH=0,4 1,4\n[TOS] DRY_RUN=1 (no touch sent)\n'
            route = [(0, 4), (1, 4)]
        with tempfile.TemporaryDirectory(dir=os.environ.get('TEMP')) as tmp:
            capture = Path(tmp) / 'ref.png'   # the gate reads a capture of the tool: 540x1170
            cv2.imwrite(str(capture), small)
            try:
                pre = special_cells.PreTouch(capture, route=route, plan_text=text, review=replay93.REVIEW, allow_marks=marked)
                pre.preflight()
                result = 'ok'
            except (special_cells.Refused, TypeError, ValueError) as error:
                result = str(error)
        rows.append((f'gate {run}/{ref} --allow-kind purify_mark --allow-cells ' + '+'.join(f'{x},{y}' for x, y in marked), result))
    return rows


def sign_rows():
    """[(name, text)]: marks.sign_over (the clean-rune test of a rune under the 淨化印記 mark) on every recorded marked cell: the three cells under the orange no-entry sign and the cells with the mark alone."""
    import collections
    import cv2
    import marks
    import turn
    if not hasattr(marks, 'sign_over'):
        return [('marks.sign_over', 'does not exist in this tree: no sign test on a marked rune')]
    sys.path.insert(0, str(turn.PHONE / 'tools'))
    import state_kinds
    seen = collections.defaultdict(list)
    for folder, pattern in (('gods-night/b', 'c44-after.png'), ('daji-yizhuan', '*.png'), ('daji-yizhuan', '*.raw')):
        for path in sorted((SHOTS / folder).glob(pattern)):
            if '.post.' in path.name:
                continue
            frame = replay93.frame_of(path)
            if frame is None or frame.shape[:2] not in ((1170, 540), (2340, 1080)):
                continue
            small = cv2.resize(frame, (540, 1170), interpolation=cv2.INTER_AREA) if frame.shape[:2] == (2340, 1080) else frame
            marked = sorted(c for c, k in state_kinds.blocked_cells(small).items() if k == 'purify_mark')
            if not marked or len(marked) > 12:
                continue
            for cell in marked:
                _, s, v, _, _ = marks.disc_stats(small, *cell)
                seen[folder].append((marks.sign_over(small, *cell) is not None, round(s), round(v), round(float(marks.noentry_scores(small)[cell[1], cell[0]]), 2)))
    return [(f'{folder}: {len(rows)} marked cells', f'refused as not clean: {sum(r[0] for r in rows)}; disc saturation {min(r[1] for r in rows)} to {max(r[1] for r in rows)}, value {min(r[2] for r in rows)} to '
             f'{max(r[2] for r in rows)}, grey sign template {min(r[3] for r in rows)} to {max(r[3] for r in rows)}') for folder, rows in seen.items()]


def dark_rows():
    """[(name, text)]: the shock look of the recorded shocked DARK runes, one capture at a time (the white test of marks.find_shocked: white SHOCK_WHITE and blue SHOCK_BLUE; issue #12: "a shocked
    Dark often reads 0.236 to 0.262"), and what a series says for the same cells."""
    import marks
    import shock_colour
    import shock_eval
    rows = []
    cmd = SHOTS / 'arena-1214' / 'cmd'
    singles = [('arena a15b1w3 4,4 reference', cmd / 'a15b1w3.ref.raw', (4, 4)), ('arena a15b2w3 4,2 reference', cmd / 'a15b2w3.ref.raw', (4, 2))]
    for name, cell in (('a15b1w3', (4, 4)), ('a15b2w3', (4, 2))):
        gate = next(m[1] for line in (cmd / 'actions.log').read_text(encoding='utf-8', errors='replace').splitlines() if (m := re.match(rf'\S+ \| (drag-gate-\d+\.raw) \| {name}\.ref\.raw ', line)))
        singles.append((f'arena {name} {cell[0]},{cell[1]} capture before the touch', cmd / gate, cell))
    total = passed = 0
    for name, path, cell in singles:
        white, blue = marks.shock_scores(replay93.frame_of(path))[cell][:2]
        ok = cell in marks.find_shocked(replay93.frame_of(path))
        total, passed = total + 1, passed + ok
        rows.append((name, f'white {white:.3f}, blue {blue:.3f}: ' + ('passes the white test' if ok else 'BELOW the limit (white %.2f, blue %.2f)' % (marks.SHOCK_WHITE, marks.SHOCK_BLUE))))
    for name, (loaded, cells, _) in shock_eval.labelled_series(SHOTS).items():
        dark = [tuple(c) for c, colour in cells.items() if colour == 'Dark']
        if not dark:
            continue
        looks = shock_colour.look_series(loaded)
        for cell in dark:
            values = [marks.shock_scores(f)[cell][:2] for f in loaded]
            hits = sum(cell in marks.find_shocked(f) for f in loaded)
            total, passed = total + len(loaded), passed + hits
            rows.append((f'series {name} Dark {cell[0]},{cell[1]} ({len(loaded)} captures)', f'white {min(v[0] for v in values):.3f} to {max(v[0] for v in values):.3f}, blue {min(v[1] for v in values):.3f} to '
                         f'{max(v[1] for v in values):.3f}: {hits} of {len(loaded)} captures pass the white test; the series says {looks.get(cell, {}).get("state", "plain")}'))
    rows.append(('all recorded Dark captures', f'{passed} of {total} single captures pass the white test (limits unchanged: white {marks.SHOCK_WHITE}, blue {marks.SHOCK_BLUE}); a series proves every labelled Dark cell'))
    return rows


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--special-cells', metavar='DIR', help='use the modules of DIR (the scripts folder of a copy of master)')
    parser.add_argument('--group', metavar='NAME')
    parser.add_argument('--only', metavar='TEXT')
    parser.add_argument('--list', action='store_true')
    chosen = parser.parse_args()
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if SHOTS is None:
        sys.exit('The recordings of the main folder are not on this machine.')
    rows = [c for c in cases() if (not chosen.group or c.group == chosen.group) and (not chosen.only or chosen.only in c.name)]
    if chosen.list:
        for c in rows:
            print(c.group, '|', c.name, '|', c.tool, '|', 'gate' if c.gate else 'dry', '|', ' '.join(c.options))
        sys.exit(0)
    replay108.use_main_store()
    bad = 0
    for c in rows:
        r = run_case(c)
        bad += r.kind == 'WRONG'
        board = '/'.join(''.join(r.letters.get((x, y), '?') for x in range(6)) for y in range(5)) if r.letters else ''
        print(' | '.join([c.group, c.name, r.kind, r.text[:420].replace('\n', ' '), ('options left out: ' + ' '.join(r.dropped)) if r.dropped else '', 'plan ' + board, 'path ' + r.path]), flush=True)
    for group, maker in (('gates', gate_rows), ('sign', sign_rows), ('dark', dark_rows)):
        if (not chosen.group or chosen.group == group) and not chosen.only:
            for name, text in maker():
                print(' | '.join([group, name, text[:520].replace('\n', ' ')]), flush=True)
    sys.exit(2 if bad else 0)
