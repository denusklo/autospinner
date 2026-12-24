"""Work order 126 (issues #80, #83; needed by #82): the wave gate and the HP-bar signal on the recorded battles, through the real tool functions. No device, no input.

    python replay126.py waves  [--part I/N] [--only TEXT] [--json OUT] [--scans FILE] [--tree DIR]
    python replay126.py still  [--part I/N] [--only TEXT] [--json OUT] [--tree DIR]
    python replay126.py pairs  [--part I/N] [--only TEXT] [--json OUT] [--tree DIR]
    python replay126.py bars   [--only TEXT] [--json OUT] [--tree DIR]
    python replay126.py prompt [--part I/N] [--only TEXT] [--json OUT] [--tree DIR]

waves   The 25 recorded arena battles whose spin.sh moves name their wave (w3a, w4m1): each move in recorded order, in a run folder of its own, with the state file as the tools keep it.
        The gate of the move is the code of spin_one.py: read_pending (the state, before the capture), then capture_gate on the recorded planning capture (arena_default: the arena mark and
        the state; work order 126: the capture against the last fingerprint of the state). A stop is followed by the read step of the operator (status.build with a name on the planning
        capture: `status.py --capture --run DIR --defender NAME`) and the gate once more. A move that was sent (exit 0 or 3) sets the touch mark; after exit 0 the recorded frame after the
        move is judged by status.build (the STATUS step of spin.sh). One row per move: first wave | wave change | same wave, stop or open, and why.
        A wave change is `outside` when the spin.sh move before it was refused (exit 1): the wave was ended by a typed plan through drag.py or by hand, and the state file has no mark of it.
still   False stops of the capture check. Every recorded move of an arena battle that has TWO captures of one still screen: its planning capture and its capture before the touch
        (drag-gate-ID.raw: 15 to 60 s later, no move between). The first one is made the last judged frame of a run folder (wave_change.update and the read, as the read step does); the
        second one goes through the gate as the planning capture of the next move. The enemy is the same in every pair, so every stop is a false stop.
pairs   Every recorded spin.sh move with its planning capture and the frame that spin.sh saved after it (NAME.ref.raw, NAME.png): the wave signal and the HP-bar answer of the two frames.
bars    Every recorded frame pair of a boss with two HP bars (fixtures/wo126/two-bar-pairs.json: consecutive saved frames of one battle): the reading of every bar, the wave signal and the HP-bar answer.
prompt  The recorded frames of an open selection prompt (fixtures/wo118/prompt-frames.json) through drag.py with a typed plan on the fake phone: the reference, and the capture before the touch.

`--tree DIR` takes the tool modules of another tree (the scripts folder of master): the table "before". `--scans FILE` keeps the text reading of each frame (turn.scan) between two runs: the
text reader is not part of this order, and one reading takes seconds. Exit 2 when a recorded wave change goes on without a read, or a prompt frame gets a touch.
"""
import argparse
from collections import Counter
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import pickle
import re
import sys
import tempfile

HERE = Path(__file__).resolve().parent
for _i, _a in enumerate(sys.argv):
    if _a == '--tree' and _i + 1 < len(sys.argv):   # the modules of another tree BEFORE the others import the ones of this tree
        sys.path.insert(0, sys.argv[_i + 1])
if not any(a == '--tree' for a in sys.argv):
    sys.path.insert(0, str(HERE))
import replay_session  # noqa: E402

BATTLES = [*(f'arena-1215/b{i}' for i in range(1, 11)), *(f'arena-1216/b{i}' for i in range(1, 6)), *(f'arena-1217/b{i}' for i in range(1, 6)), *(f'sat-1212/b{i}' for i in range(1, 6))]
FIXTURES = HERE / 'fixtures'
SKIP = ('skill-task-20261203', 'fake-sonnet', 'fake2-sonnet', 'fake3-sonnet')   # replays and fake-phone runs: no recording of their own


def frame_of(path):
    """The 540x1170 BGR frame of a recorded .raw, .png or .jpg file."""
    import cv2
    import numpy as np
    import drag
    import enemy
    path = Path(path)
    if path.suffix == '.raw':
        return drag.raw_frame(path.read_bytes())
    frame = cv2.imdecode(np.fromfile(str(path), np.uint8), cv2.IMREAD_COLOR)
    if frame is None:
        raise ValueError(f'{path.name} is not a picture')
    return enemy.small_frame(frame)


class Scans:
    """turn.scan with a memory of its results by the bytes of the frame (FILE, a pickle; None: no file)."""
    def __init__(self, file):
        self.file, self.known, self.dirty = Path(file) if file else None, {}, False
        if self.file and self.file.is_file():
            self.known = pickle.loads(self.file.read_bytes())

    def install(self):
        import turn
        real = turn.scan

        def scan(frame, reader, *args, **kwargs):
            key = hashlib.sha256(frame.tobytes()).hexdigest()
            if key not in self.known:
                self.known[key], self.dirty = real(frame, reader, *args, **kwargs), True
            return dict(self.known[key])
        turn.scan = scan
        return self

    def save(self):
        if self.file and self.dirty:
            self.file.write_bytes(pickle.dumps(self.known))


def part_of(rows, part):
    if not part:
        return rows
    i, n = map(int, part.split('/'))
    return rows[i::n]


# ---- waves -------------------------------------------------------------------------------------------------------------------------
def gate(folder, frame):
    """('open', '') or ('read', why): the gate of one spin.sh move without an arena option, on its planning capture."""
    import spin_one
    import turn
    arena = dict(defender=None, arena=False, use_ignores=False)
    check = getattr(spin_one, 'capture_gate', None) or spin_one.arena_default   # work order 126: capture_gate = arena_default, then the capture against the state
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            spin_one.read_pending(folder, arena)
            check(folder, arena, frame)
        return 'open', ''
    except turn.Stop as stop:
        text = str(stop)
        if not text.startswith('read_defender'):
            raise
        why = re.search(r'READ_DEFENDER: (.*?)\. Long-press', text)
        return 'read', why[1] if why else text[:200]


def cause(why):
    """The kind of a stop: first (the first wave), capture (work order 126: the planning capture is not the last judged frame), touch (a move without a judged frame), signal (the frame after the move before)."""
    if 'first wave' in why or 'battle before ended' in why:
        return 'first'
    if 'planning capture' in why:
        return 'capture'
    if 'no frame after it was judged' in why:
        return 'touch'
    return 'signal'


def waves(battles, reader):
    import status
    import wave_change
    rows = []
    for battle in battles:
        folder = replay_session.resolve(battle)
        turns = [t for t in replay_session.parse_actions(folder) if t.kind == 'spin' and re.match(r'w\d', t.name) and (folder / t.ref).is_file()]
        with tempfile.TemporaryDirectory(prefix='replay126-', dir=os.environ.get('TEMP')) as tmp:
            run, last = Path(tmp), None
            for n, t in enumerate(turns):
                ref, wave = frame_of(folder / t.ref), re.match(r'w(\d+)', t.name)[1]
                what = 'first wave' if last is None else 'wave change' if last != wave else 'same wave'
                row = dict(name=f'{battle}/{t.name}', what=what, exit=t.live_exit, dry=t.dry, exit_before=turns[n - 1].live_exit if n else None)
                row['outside'] = what == 'wave change' and not (turns[n - 1].live_exit in (0, 3) and not turns[n - 1].dry)
                row['gate'], row['why'] = gate(run, ref)
                row['cause'] = cause(row['why']) if row['gate'] == 'read' else ''
                if row['gate'] == 'read':
                    notes = []
                    with contextlib.redirect_stdout(io.StringIO()):
                        status.build(ref, reader, run_dir=run, notes=notes, read='unlisted', arena=True)
                    row['read_recorded'] = not any('READ_NOT_RECORDED' in x for x in notes)
                    row['then'] = gate(run, ref)[0]
                last = wave
                if t.live_exit in (0, 3) and not t.dry:
                    wave_change.mark_touch(run)
                    image = folder / f'{t.name}.png'
                    if t.live_exit == 0 and image.is_file():
                        after = frame_of(image)
                        line = status.build(after, reader, before=ref, run_dir=run, notes=[], arena=wave_change.arena_seen(after))
                        row['signal'] = ' '.join(w for w in line.split() if w.startswith(('wave_changed=', 'bar_changed=', 'sub_wave=', 'screen=', 'enemy_hp=')))
                rows.append(row)
                print(' | '.join(f'{k}={v}' for k, v in row.items() if v not in ('', None)), flush=True)
    return rows


def waves_summary(rows):
    out = []
    for what in ('first wave', 'wave change', 'same wave'):
        mine = [r for r in rows if r['what'] == what]
        out.append(f'{what}: {len(mine)} moves; stop for a read {sum(r["gate"] == "read" for r in mine)}, go on {sum(r["gate"] == "open" for r in mine)}; why a stop: {dict(Counter(r["cause"] for r in mine if r["gate"] == "read"))}')
    changes = [r for r in rows if r['what'] == 'wave change']
    outside = [r for r in changes if r['outside']]
    out.append(f'wave changes that the tools sent themselves (the move before: exit 0 or 3): {len(changes) - len(outside)}, stop {sum(r["gate"] == "read" for r in changes if not r["outside"])}')
    out.append(f'wave changes that ended OUTSIDE the tools (the move before was refused): {len(outside)}, stop {sum(r["gate"] == "read" for r in outside)}; go on: {[r["name"] for r in outside if r["gate"] == "open"]}')
    out.append(f'wave changes that go on without a read: {[r["name"] for r in changes if r["gate"] == "open"]}')
    out.append(f'same-wave moves that stop: {[(r["name"], r["cause"]) for r in rows if r["what"] == "same wave" and r["gate"] == "read"]}')
    out.append(f'read step: recorded {sum(bool(r.get("read_recorded")) for r in rows)} of {sum("read_recorded" in r for r in rows)}; gate open after it {sum(r.get("then") == "open" for r in rows)}')
    out.append(f'frames after a move: {dict(Counter(" ".join(w for w in r["signal"].split() if not w.startswith(("enemy_hp=",))) for r in rows if "signal" in r))}')
    return out


# ---- still -------------------------------------------------------------------------------------------------------------------------
def still(folders):
    import wave_change
    rows = []
    for rel in folders:
        folder = replay_session.resolve(rel)
        for t in replay_session.parse_actions(folder):
            if not t.gate or not t.ref or not (folder / t.ref).is_file() or not (folder / t.gate['id']).is_file():
                continue
            try:
                first, second = frame_of(folder / t.ref), frame_of(folder / t.gate['id'])
            except ValueError:
                continue
            if not wave_change.arena_seen(first):
                continue
            with tempfile.TemporaryDirectory(prefix='replay126-', dir=os.environ.get('TEMP')) as tmp:
                run = Path(tmp)
                wave_change.update(run, first, arena=True)
                wave_change.acknowledge(run, 'unlisted')
                answer, why = gate(run, second)
            verdict = wave_change.judge_frames(first, second, arena=True)
            row = dict(name=f'{rel}/{t.name}', gate=answer, share=round(verdict.share, 3) if verdict.share is not None else None, why=why[:230])
            rows.append(row)
            print(' | '.join(f'{k}={v}' for k, v in row.items() if v not in ('', None)), flush=True)
    return rows


def still_summary(rows):
    shares = sorted(r['share'] for r in rows if r['share'] is not None)
    stops = [r for r in rows if r['gate'] == 'read']
    return [f'two captures of one still arena screen: {len(rows)} pairs; the second one passes the gate {len(rows) - len(stops)}, stops {len(stops)} (false stops)',
            f'picture share of the pairs: median {shares[len(shares) // 2] if shares else None}, highest {shares[-3:]}',
            *(f'  stop: {r["name"]} share {r["share"]}: {r["why"]}' for r in stops)]


# ---- pairs -------------------------------------------------------------------------------------------------------------------------
def sessions():
    """Every recorded run folder with an actions.log, as a path relative to the recordings."""
    root = replay_session.data_root()
    found = []
    for log in sorted(root.rglob('actions.log')):
        rel = log.parent.relative_to(root).as_posix()
        if rel and not rel.startswith(SKIP):
            found.append(rel)
    return found


def answers(before, after, arena):
    """The wave signal and the HP-bar answer of two frames, with the functions of the tree in use."""
    import enemy
    import wave_change
    verdict = wave_change.judge_frames(before, after, arena=arena)
    out = dict(wave=verdict.changed, code=verdict.code, bar_changed=verdict.bar_changed, hp_before=enemy.hp_text(before) or '-', hp_after=enemy.hp_text(after) or '-')
    if hasattr(verdict, 'sub_wave'):   # work order 126: the HP-bar answer is part of the one signal
        out.update(sub_wave=verdict.sub_wave, sub_why=verdict.sub_reason)
    else:   # before: only the service had one (bridge/rules.py)
        sys.path.insert(0, str(Path(wave_change.__file__).resolve().parents[4] / 'bridge'))
        import rules
        out['sub_wave'], out['sub_why'] = rules.sub_wave(rules.bars(before), rules.bars(after))
    return out


def pairs(folders):
    import wave_change
    rows = []
    for rel in folders:
        folder = replay_session.resolve(rel)
        for t in replay_session.parse_actions(folder):
            image = folder / f'{t.name}.png'
            if t.kind != 'spin' or t.live_exit != 0 or not (folder / t.ref).is_file() or not image.is_file():
                continue
            try:
                before, after = frame_of(folder / t.ref), frame_of(image)
            except ValueError:
                continue
            arena = bool(wave_change.arena_seen(before))
            row = dict(name=f'{rel}/{t.name}', arena=arena, dry=t.dry, **answers(before, after, arena))
            rows.append(row)
            print(' | '.join(f'{k}={v}' for k, v in row.items()), flush=True)
    return rows


def pairs_summary(rows):
    out = [f'pairs: {len(rows)} (arena {sum(r["arena"] for r in rows)}, stage {sum(not r["arena"] for r in rows)}; {sum(r["dry"] for r in rows)} of them are dry runs: no move between the two frames; they are left out below)']
    rows = [r for r in rows if not r['dry']]
    for arena in (True, False):
        mine = [r for r in rows if r['arena'] == arena]
        out.append(f'{"arena" if arena else "stage"}: wave signal {dict(Counter(r["wave"] for r in mine))}; HP-bar answer {dict(Counter(r["sub_wave"] for r in mine))}; both {dict(Counter((r["wave"], r["sub_wave"]) for r in mine))}')
    two = [r for r in rows if '+' in r['hp_before'] + r['hp_after']]
    out.append(f'pairs with a two-bar reading: {len(two)}: {dict(Counter((r["wave"], r["sub_wave"]) for r in two))}')
    return out


# ---- bars --------------------------------------------------------------------------------------------------------------------------
def bars(only=''):
    listed = json.loads((FIXTURES / 'wo126' / 'two-bar-pairs.json').read_text(encoding='utf-8'))
    root, rows = replay_session.data_root(), []
    for entry in listed:
        a, b = entry['before'], entry['after']
        if only and only not in a:
            continue
        if not ((root / a).is_file() and (root / b).is_file()):
            continue
        before, after = frame_of(root / a), frame_of(root / b)
        row = dict(before=a, after=b.rsplit('/', 1)[-1], truth=entry.get('truth', ''), **answers(before, after, False))
        rows.append(row)
        print(' | '.join(f'{k}={v}' for k, v in row.items()), flush=True)
    return rows


def bars_summary(rows):
    out = [f'two-bar pairs: {len(rows)}; wave signal {dict(Counter(r["wave"] for r in rows))}; HP-bar answer {dict(Counter(r["sub_wave"] for r in rows))}']
    for truth in sorted({r['truth'] for r in rows}):
        mine = [r for r in rows if r['truth'] == truth]
        out.append(f'truth `{truth}`: {len(mine)}: {dict(Counter((r["wave"], r["sub_wave"]) for r in mine))}')
    return out


# ---- prompt ------------------------------------------------------------------------------------------------------------------------
PLAN = 'path=0,4 1,4 2,4 2,3\n'   # a typed plan as the commander writes it: only the route (drag.route)


def typed_drag(reference, live):
    """drag.main with a typed plan on the fake phone: (exit code, touch packets, the text of the refusal). REFERENCE: the file that the commander captured; LIVE: the frame of the capture before the touch."""
    import cv2
    import drag
    import fake_device
    out, err = io.StringIO(), io.StringIO()
    with tempfile.TemporaryDirectory(prefix='replay126-', dir=os.environ.get('TEMP')) as tmp:
        run = Path(tmp)
        ref, plan, gate_file = run / 'ref.raw', run / 'typed.plan', run / 'live.raw'
        ref.write_bytes(cv2.cvtColor(frame_of(reference), cv2.COLOR_BGR2RGB).tobytes())
        gate_file.write_bytes(cv2.cvtColor(frame_of(live), cv2.COLOR_BGR2RGB).tobytes())
        plan.write_text(PLAN, encoding='utf-8')
        scene = fake_device.Scene('prompt', pre=[str(ref)], gate=str(gate_file), post=None)
        dev = fake_device.FakeDevice([scene], advance_on_drag=False)
        code, text = None, ''
        with dev.installed(), fake_device.environment('FAKE0001'), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = drag.main([str(run), str(ref), str(plan)])
            except fake_device.RecordingEnded as error:
                text = f'RECORDING ENDS: {error}'
            except (OSError, ValueError) as error:
                code, text = 1, str(error)
        packets = sum(len(d.events) for d in dev.drags)
        log = run / 'actions.log'
        if not text and log.is_file():
            m = re.search(r'exit=\d \| (.*)$', log.read_text(encoding='utf-8', errors='replace'), re.M)
            text = m[1] if m else ''
    return code, packets, text


def send_only(live):
    """The send path alone (drag.send_once on the fake phone) with a reference board that EQUALS the capture before the touch: (touch packets, the text of the refusal). This is the case
    of a prompt that opened after the reference was taken and checked."""
    import cv2
    import drag
    import fake_device
    frame = frame_of(live)
    with tempfile.TemporaryDirectory(prefix='replay126-', dir=os.environ.get('TEMP')) as tmp:
        gate_file = Path(tmp) / 'live.raw'
        gate_file.write_bytes(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB).tobytes())
        dev = fake_device.FakeDevice([fake_device.Scene('prompt', pre=[str(gate_file)], gate=str(gate_file), post=None)], advance_on_drag=False)
        text = ''
        with dev.installed(), fake_device.environment('FAKE0001'), contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            try:
                drag.send_once(drag.adb_command(), drag.route(PLAN), drag.board(frame), Path(tmp) / 'drag-gate-1.raw', drag.Attempt(), log=lambda _: None)
            except fake_device.RecordingEnded as error:
                text = f'RECORDING ENDS: {error}'
            except (OSError, ValueError) as error:
                text = str(error)
        return sum(len(d.events) for d in dev.drags), text


def prompt(cases):
    root, rows = replay_session.data_root(), []
    for name, is_open in cases:
        code, packets, text = typed_drag(root / name, root / name)
        reason = re.search(r'selection_prompt\w*', text)
        row = dict(name=name, open=is_open, exit=code, touch_packets=packets, reason=reason[0] if reason else re.sub(r'\s+', ' ', text)[:110])
        sent, why = send_only(root / name)
        reason = re.search(r'selection_prompt\w*', why)
        row.update(send_packets=sent, send_reason=reason[0] if reason else re.sub(r'\s+', ' ', why)[:110])
        rows.append(row)
        print(' | '.join(f'{k}={v}' for k, v in row.items()), flush=True)
    return rows


def prompt_cases():
    data = json.loads((FIXTURES / 'wo118' / 'prompt-frames.json').read_text(encoding='utf-8'))
    root = replay_session.data_root()
    return [(name, is_open) for key, is_open in (('open', True), ('closed', False)) for name in data[key] if (root / name).is_file()]


def prompt_summary(rows):
    opened, closed = [r for r in rows if r['open']], [r for r in rows if not r['open']]
    return [f'open prompt: {len(opened)} frames; touch-down {sum(r["touch_packets"] > 0 for r in opened)}; refused with the reason selection_prompt {sum(r["reason"].startswith("selection_prompt") and not r["touch_packets"] for r in opened)}; '
            f'other reasons {dict(Counter(r["reason"][:50] for r in opened if not r["reason"].startswith("selection_prompt")))}',
            f'open prompt, the send path alone (the reference board equals the capture): touch-down {sum(r["send_packets"] > 0 for r in opened)}; refused with the reason selection_prompt '
            f'{sum(r["send_reason"].startswith("selection_prompt") and not r["send_packets"] for r in opened)}',
            f'after the last tap: {len(closed)} frames; called a prompt {sum(r["reason"].startswith("selection_prompt") or r["send_reason"].startswith("selection_prompt") for r in closed)}; touch-down {sum(r["touch_packets"] > 0 for r in closed)} '
            f'(the send path alone: {sum(r["send_packets"] > 0 for r in closed)})']


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    p.add_argument('mode', choices=['waves', 'still', 'pairs', 'bars', 'prompt'])
    p.add_argument('--part', metavar='I/N')
    p.add_argument('--only', metavar='TEXT', default='')
    p.add_argument('--json', type=Path)
    p.add_argument('--scans', type=Path)
    p.add_argument('--tree', metavar='DIR')
    a = p.parse_args(argv)
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    replay_session.use_main_folder_data()
    if not (replay_session.data_root() / 'arena-1215').is_dir():
        sys.exit('The recordings of the main folder are not on this machine.')
    bad = 0
    if a.mode == 'waves':
        import screen
        scans = Scans(a.scans).install()
        try:
            rows = waves(part_of([b for b in BATTLES if a.only in b], a.part), screen.engine())
        finally:
            scans.save()
        lines = waves_summary(rows)
        bad = any(r['what'] == 'wave change' and r['gate'] == 'open' for r in rows)
    elif a.mode == 'still':
        rows = still(part_of([s for s in sessions() if a.only in s], a.part))
        lines = still_summary(rows)
    elif a.mode == 'pairs':
        rows = pairs(part_of([s for s in sessions() if a.only in s], a.part))
        lines = pairs_summary(rows)
    elif a.mode == 'bars':
        rows = bars(a.only)
        lines = bars_summary(rows)
    else:
        rows = prompt(part_of([c for c in prompt_cases() if a.only in c[0]], a.part))
        lines = prompt_summary(rows)
        bad = any(r['open'] and (r['touch_packets'] or r['send_packets']) for r in rows)
    print('\n'.join(lines))
    if a.json:
        a.json.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding='utf-8')
    return 2 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
