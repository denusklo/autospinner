"""Work order 122: do the readers and the gate say the same about the frame that the app would make (2x2 average of a native picture) as about the frame of the tools (scaled by the phone,
`screenrecord --size 540x1170`)? Recorded pictures only (read only), no phone, no adb.

    python bridge/reduced_table.py --rule [--part I/N]       every native battle picture: is the 2x2 average, (sum + 2) / 4 rounded down, the reduction of the Python tools, byte for byte?
    python bridge/reduced_table.py --pairs FILE [--part I/N]    find the pairs: a native PNG and a raw recorder frame of the same board, at most 180 s apart; one line of JSON each into FILE
    python bridge/reduced_table.py --readers FILE [--part I/N] [--text | --cells]   every reader on both pictures of each pair (--text: the text reader of the screen, seconds for each picture; --cells: only the check of every cell)
    python bridge/reduced_table.py --verdicts FILE [--part I/N]   plan and confirm through HTTP on both pictures of each pair

Between the two pictures of a pair the game moves (enemy, glow, sparks). Two controls keep that apart from the scaling:
    mixed    the recorder frame with the pixels of the 2x2 frame wherever the two differ by at most STILL levels: it differs from the recorder frame by the scaling ONLY
    second   another recorder frame of the same board: what the readers say about two captures of the tools
"""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import struct
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import seam  # noqa: E402  (the import path of the tools)
import cv2  # noqa: E402
import numpy as np  # noqa: E402
import drag  # noqa: E402
import replay_session  # noqa: E402
import turn  # noqa: E402

NEAR_S, STILL = 180, 3   # seconds between the two files of a pair; levels of a colour channel that the scaling can change (2 were measured)
NOT_PLAYED = ('fake', 'eval', 'emulator', 'skill-task', 'bridge')   # folders without pictures of the phone


def two_by_two(native):
    """The rule of the app: the average of 2x2 pixels, (sum + 2) / 4 rounded down, for each colour."""
    n = native.astype(np.uint16)
    return ((n[0::2, 0::2] + n[0::2, 1::2] + n[1::2, 0::2] + n[1::2, 1::2] + 2) // 4).astype(np.uint8)


def files(folder):
    """([(time, path)] of the raw recorder frames, [(time, path)] of the native PNG files) under FOLDER."""
    raws, natives = [], []
    for root, _, names in os.walk(folder):
        for name in names:
            path = Path(root) / name
            if name.endswith('.raw'):
                found = path.stat()
                if found.st_size == drag.RAW_BYTES:
                    raws.append((found.st_mtime, path))
            elif name.endswith('.png'):
                with path.open('rb') as data:
                    head = data.read(26)
                if head[:8] == b'\x89PNG\r\n\x1a\n' and struct.unpack('>II', head[16:24]) == (1080, 2340):
                    natives.append((path.stat().st_mtime, path))
    return sorted(raws), sorted(natives)


def folders(shots):
    return [d for d in sorted(shots.iterdir()) if d.is_dir() and not d.name.startswith(NOT_PLAYED)]


def same_board(a, b):
    try:
        return bool(a.any() and b.any()) and not drag.changed_cells(a, b)
    except drag.GuardRefusal:   # one flat colour
        return False


def pairs_of(shots, folder, part, parts):
    """One pair for each native picture that has a recorder frame of the same board near it: dict(native, raw, second, seconds)."""
    raws, natives = files(folder)
    kept = {}

    def board(path):
        if path not in kept:
            kept[path] = drag.board(drag.raw_frame(path.read_bytes())).copy()
        return kept[path]
    for n, (when, path) in enumerate(natives):
        near = sorted((abs(when - t), p) for t, p in raws if abs(when - t) <= NEAR_S)
        if n % parts != part or not near:
            continue
        image = cv2.imread(str(path))
        if image is None:
            continue
        mine, found = drag.board(two_by_two(image)), []
        for seconds, other in near[:8]:
            if same_board(board(other), mine):
                found.append((seconds, other))
        if found:
            name = lambda p: p.relative_to(shots).as_posix()   # noqa: E731
            second = next((name(p) for _, p in found[1:] if p.read_bytes() != found[0][1].read_bytes()), None)
            yield dict(native=name(path), raw=name(found[0][1]), second=second, seconds=round(found[0][0], 1))


def mixed(raw, small):
    """RAW with the pixels of SMALL wherever the two differ by at most STILL: the same picture, scaled in the other way."""
    still = (cv2.absdiff(raw, small).max(axis=2) <= STILL)[..., None]
    return np.where(still, small, raw)


def _said(call):
    try:
        return call()
    except (turn.Stop, ValueError) as error:
        return 'stop ' + str(error)[:160]


def readings(frame, reader=None, only=False):
    """{reader: what it says} about one 540x1170 frame, without scores: cells, kinds, colours, percentages, labels, refusals."""
    import defender
    import marks
    import rules
    import selection_prompt
    import special_cells
    import state_kinds
    import status
    import symbol_runes
    import wave_change
    if reader is not None:
        data = turn.scan(frame, reader)
        return dict(text={k: data.get(k) for k in ('hp', 'enemy_cd', 'result', 'transition', 'victory', 'settling')}, screen=seam.screen_state(frame, data))
    at = lambda cells: sorted(f'{x},{y}' for x, y in cells)   # noqa: E731
    named = lambda cells: {f'{x},{y}': v for (x, y), v in sorted(cells.items())}   # noqa: E731

    def cells():
        import subprocess
        out = subprocess.run(['node', str(turn.PHONE / 'autospin.js'), '--turn-frame', '--dry', '--inspect-cells', '--cell-rgb'], input=turn.frame_input(frame), stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        lines = [line[6:] for line in out.stdout.decode('utf-8', 'replace').splitlines() if line.startswith('[TOS] ')]
        keep = [line for line in lines if line.startswith(('ORDINARY_CELLS=', 'ABORT=', 'POSITION_CELLS=', 'OUTLINE', 'PURIFY'))]
        rgb = next((line[9:].split(',') for line in lines if line.startswith('CELL_RGB=')), [])   # NAME:R-G-B:FLAG; the mean colour is a number, not a reading
        return keep + [entry.split(':')[0] + ':' + entry.rsplit(':', 1)[-1] for entry in rgb]

    def known():
        found = marks.analyse(frame)
        return dict(go=found.go, end=found.end, skulls=at(found.skulls), noentry=named(found.noentry), locked=named(found.locked), position=named(found.position))

    def icon():
        seen = defender.read(frame)
        return dict(label=seen.label, flags=list(seen.flags), stop=bool(seen.stop))
    def cell_check():
        """turn.ordinary, the check of every cell of a plan, with the colours that the reader names: its stop, or the rules that it used. None: the reader already stops on this board."""
        found = next((line[15:].split(',') for line in cells() if line.startswith('ORDINARY_CELLS=')), None)
        if found is None:
            return None
        board, gallery = drag.board(frame), turn.atlas()
        exact = sum(any(name == label and np.array_equal(cell, example) for name, example in gallery) for cell, label in zip(turn.tiles(board), found))
        return dict(looks_for_outlines=30 - exact < turn.CELL_GLOBAL_MIN, says=_said(lambda: 'passes' if turn.ordinary(board, found, gallery) is not None else None))
    if only:
        return dict(cell_check=_said(cell_check))
    calls = dict(
        cells=cells, cell_check=cell_check, marks=known, shocked=lambda: at(marks.find_shocked(frame)), overlays=lambda: sorted(marks.find_overlays(frame)), buoy=lambda: (marks.find_buoy(frame), bool(marks.buoy_dimmed(frame))),
        bloodbath=lambda: bool(marks.find_bloodbath(frame)), monochrome=lambda: bool(symbol_runes.monochrome_board(frame)),
        states=lambda: {f'{x},{y}': [(s.state, bool(s.confident)) for s in v] for (x, y), v in sorted(state_kinds.recognise(frame).cells.items())},
        badges=lambda: (lambda b: dict(accepted=named(b.accepted), refused=at(b.refused), unsure=at(b.unsure)))(special_cells.badges_of(frame)),
        enhanced=lambda: named(turn.enhanced_marks(frame)[0]), frozen=lambda: named(turn.frozen_marks(frame)[0]), shields=lambda: named(turn.shield_marks(frame)[0]),
        info=lambda: named(turn.info_marks(frame)[0]), prompt=lambda: selection_prompt.read(frame).state, dim=lambda: status.board_dim(frame), moving=lambda: bool(turn.arena_unsettled(frame)),
        arena=lambda: wave_change.arena_seen(frame), bars=lambda: [(b['x0'], b['x1'], b['upper'], b['lower']) for b in rules.bars(frame)], icon=icon)
    return {name: _said(call) for name, call in calls.items()}


def differ(a, b):
    return [name for name in a if json.dumps(a[name], default=str) != json.dumps(b[name], default=str)]


def compare(shots, pair, reader=None, only=False):
    raw = drag.raw_frame((shots / pair['raw']).read_bytes())
    small = two_by_two(cv2.imread(str(shots / pair['native'])))
    diff = cv2.absdiff(raw, small)
    tools, app, both = (readings(image, reader, only) for image in (raw, small, mixed(raw, small)))
    second = readings(drag.raw_frame((shots / pair['second']).read_bytes()), reader, only) if pair['second'] and tools != app else None   # the control is only necessary where the two pictures differ
    row = dict(pair, board_max=int(drag.board(diff).max()), still_share=round(float((diff.max(axis=2) <= STILL).mean()), 4), app=differ(tools, app), scaling=differ(tools, both), second_capture=differ(tools, second) if second else None)
    row['said'] = {name: dict(tools=tools[name], app=app[name], mixed=both[name], **({'second': second[name]} if second else {})) for name in dict.fromkeys(row['app'] + row['scaling'] + (['cell_check'] if only else []))}
    return row


def verdicts(service, app, shots, pair):
    """What plan and confirm say when the planning frame and the live frame both come from the recorder, both from the 2x2 rule, and both from the mixed picture."""
    import replay_client
    raw = drag.raw_frame((shots / pair['raw']).read_bytes())
    small = two_by_two(cv2.imread(str(shots / pair['native'])))
    row, images = dict(pair), dict(tools=raw, app=small, mixed=mixed(raw, small))
    for name, image in images.items():   # each is sent with the label `recorder`: for the 2x2 pictures it is false, and the service cannot know
        data = cv2.cvtColor(image, cv2.COLOR_BGR2RGB).tobytes()
        app.start()
        if replay_client.arena(data):
            app.read(replay_client.another(data, 2))
        plan = app.plan(data)
        said = dict(code=(plan.get('refused') or {}).get('code'), text=(plan.get('refused') or {}).get('text'), need='need' in plan)
        if 'plan' in plan:
            open_plan = service.bridge.session.plan   # the settle time is not the matter here: both clocks are moved
            open_plan['received'] -= 1
            open_plan['stamp'] -= 1_000_000_000
            gate = app.confirm(plan['plan'], lambda: replay_client.another(data))
            said = dict(board=plan['board'], path=plan['path'], rules=sorted(f'{r["rule"]}={r["value"]}' for r in plan['rules']), icon=plan['enemy_icon'], hp=plan['enemy_hp'], go=gate.get('go'), code=(gate.get('refused') or {}).get('code'))
        row[name] = said
    row['app_equal'], row['scaling_equal'] = row['app'] == row['tools'], row['mixed'] == row['tools']
    return row


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    p.add_argument('--rule', action='store_true')
    p.add_argument('--pairs', type=Path, metavar='FILE')
    p.add_argument('--readers', type=Path, metavar='FILE')
    p.add_argument('--verdicts', type=Path, metavar='FILE')
    p.add_argument('--text', action='store_true')
    p.add_argument('--cells', action='store_true', help='with --readers: only the check of every cell (turn.ordinary)')
    p.add_argument('--part', default='0/1', metavar='I/N')
    p.add_argument('--out', type=Path, help='one line of JSON for each picture or pair')
    a = p.parse_args(argv)
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    cv2.setNumThreads(1)   # the parts run side by side
    replay_session.use_main_folder_data()
    import known_states
    shots = replay_session.data_root()
    known_states.REVIEW = Path(os.environ.get('TOS_REVIEW') or shots.parent / 'datasets' / 'review')
    part, parts = map(int, a.part.split('/'))
    rows = []

    def keep(row, path):
        rows.append(row)
        if path:
            with path.open('a', encoding='utf-8') as out:
                out.write(json.dumps(row, ensure_ascii=False, default=str) + '\n')
    if a.rule:
        natives = [path for d in folders(shots) for _, path in files(d)[1]][part::parts]
        for path in natives:
            image = cv2.imread(str(path))
            if image is not None:
                rows.append(bool(np.array_equal(two_by_two(image), drag.fast_png(image))))
        print(f'native pictures {len(rows)}: 2x2 average equal to the reduction of the tools {sum(rows)}, different {len(rows) - sum(rows)}')
        return 0
    if a.pairs:
        for folder in folders(shots):
            for pair in pairs_of(shots, folder, part, parts):
                keep(pair, a.pairs)
        print(f'pairs {len(rows)}')
        return 0
    todo = [json.loads(line) for line in (a.readers or a.verdicts).read_text(encoding='utf-8').splitlines()]
    todo = sorted(todo, key=lambda r: r['native'])[part::parts]
    if a.verdicts:
        import replay_client
        turn.scan = lambda *_: dict(warnings=[], result=False, dialog=[], buttons=[], transition=False, hp=(900, 1000), enemy_cd=None, cd_complete=False)   # the read step of the arena opens every wave here
        few = dict(full=(('--search-ms=0', '--search-states=20000'), None))
        with tempfile.TemporaryDirectory(prefix='bridge-reduced-') as runs, replay_client.Service(Path(runs), speeds=few) as service:
            app = service.app()
            for pair in todo:
                keep(verdicts(service, app, shots, pair), a.out)
        print(f'pairs {len(rows)}: the app frame gives another answer {sum(not r["app_equal"] for r in rows)}, the scaling alone {sum(not r["scaling_equal"] for r in rows)}')
        return 0
    tools = seam.Seam().install()   # the node processes of the service: the same readings, faster
    reader = seam.warm_up() if a.text else None
    try:
        for pair in todo:
            keep(compare(shots, pair, reader, a.cells), a.out)
    finally:
        tools.close()
    for title, key in (('app frame against the frame of the tools', 'app'), ('scaling alone', 'scaling'), ('second capture of the tools, where the app frame differs', 'second_capture')):
        mine = [r for r in rows if r[key] is not None]
        print(f'{title}: pairs {len(mine)}, every reader equal {sum(not r[key] for r in mine)}; different by reader {dict(Counter(n for r in mine for n in r[key]).most_common())}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
