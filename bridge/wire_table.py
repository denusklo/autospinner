"""Work order 147: where the time between the picture and the GO goes, and how many bytes go over the line. Recorded files only (read only). No phone, no adb.

    python bridge/wire_table.py --before LOGCAT RUN [--since HH:MM:SS] [--until HH:MM:SS]   each plan and confirm of a run folder of the bridge, joined with the log of the app (a logcat file)
    python bridge/wire_table.py --sends [--part I/N] [--own FOLDER ...] [--both N] [--json FILE]
                                                each recorded send through the real service (HTTP) as the app of order 147 sends it; each N-th one also as the app before it (whole frames): the answers must be equal
    python bridge/wire_table.py --sizes [--part I/N] [--json FILE]     the same frames of each recorded send without the service: only the bytes, each frame rebuilt by frames.unpack (fast: all recorded sends)
    python bridge/wire_table.py --lines FILE [FILE ...]     the bytes of each call, and the time of its upload at 20, 5 and 1 Mbit/s, from the JSON files of --sends and --sizes

`Phone` is the rule of the app (android/.../net/Packing.kt) in Python, line for line: a frame of the recorder goes packed, and as the difference to the newest frame that the service surely has.
The time of an upload here is bytes * 8 / line speed: no delay of the line, no start of a connection. --before has what was measured.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import statistics
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import seam  # noqa: E402  (the import path of the tools)
import clock as clocks  # noqa: E402
import frames as frame_heads  # noqa: E402
import replay_client  # noqa: E402
import replay_session  # noqa: E402

LINES = (20, 5, 1)          # Mbit/s up: home Wi-Fi, a weak Wi-Fi or a good mobile line, a mobile line through a relay
KEPT = ('board', 'path', 'combos', 'moves', 'enemy_hp', 'enemy_icon', 'warnings', 'go', 'same_pixels', 'wave', 'sub_wave', 'settled', 'board_changed', 'need')   # of an answer: what must not depend on the way of the frame


class Phone(replay_client.App):
    """The app of work order 147. `held`: number of the ID -> whole bytes of the frames that the service has read (an answer without a refusal named them). `newest`: the last ID of the service, or a
    larger number. A base counts while fewer than BASES IDs came after it. `calls`: (call, bytes of the body, [base or 'alone' or 'whole']) of each request."""
    WHOLE, BASES, ALONE_LIKELY, BROKEN = frame_heads.SIZES['recorder'], 4, 800_000, ('base_gone', 'bad_frame')

    def __init__(self, *args, **options):
        super().__init__(*args, **dict(options, stamps=True, pack=False))
        self.held, self.newest, self.calls, self.ways = {}, 0, [], []

    def forget(self):
        self.held, self.newest = {}, 0

    def start(self, **fields):
        self.forget()
        super().start(**fields)

    def _entry(self, frame):
        plain = dict(stamp=getattr(frame, 'stamp', None) or self.clock.stamp(), format={self.WHOLE: 'recorder', 16 + 1080 * 2340 * 4: 'screencap'}.get(len(frame), 'png'))
        if len(frame) != self.WHOLE:
            self.ways.append('whole')
            return dict(plain, bytes=len(frame)), frame
        name = max((n for n in self.held if self.newest - n < self.BASES), default=None)
        difference = frame_heads.pack(frame, self.held[name]) if name else None
        alone = frame_heads.pack(frame) if difference is None or len(difference) > self.ALONE_LIKELY else None
        data, base = (difference, name) if difference is not None and (alone is None or len(difference) <= len(alone)) else (alone, None)
        if len(data) >= len(frame):
            self.ways.append('whole')
            return dict(plain, bytes=len(frame)), frame
        self.ways.append(f'f{base}' if base else 'alone')   # the base, for the tables
        return dict(plain, bytes=len(data), packed=True, sha256=sha256(frame).hexdigest(), **({'base': f'f{base}'} if base else {})), data

    def send(self, name, body, datas=(), frames=()):
        self.ways = self.ways[-len(frames):] if frames else []
        try:
            answer = super().send(name, body, datas, frames)
        except Exception:
            self.forget()   # no usable answer: nobody knows what the service has
            raise
        finally:
            self.calls.append((name, self.wire, list(self.ways)))
        self.answered(frames, answer.get('frame_ids'), (answer.get('refused') or {}).get('code'))
        return answer

    def answered(self, frames, ids, refused):
        found = [re.fullmatch(r'f([1-9][0-9]{0,8})', name, re.A) if isinstance(name, str) else None for name in ids or ()]
        numbers = [int(m[1]) for m in found if m]
        if len(numbers) != len(found) or len(numbers) > len(frames) or any(b != a + 1 for a, b in zip(numbers, numbers[1:])):
            return self.forget()
        if refused in self.BROKEN:
            self.held = {}
        self.newest = numbers[-1] if numbers else self.newest + len(frames)
        if refused is None and len(numbers) == len(frames):
            self.held.update((n, bytes(f)) for n, f in zip(numbers, frames) if len(f) == self.WHOLE)
        self.held = {n: f for n, f in self.held.items() if self.newest - n < self.BASES and n <= self.newest}


class Today(replay_client.App):
    """The app before work order 147: each frame whole, with its format and its stamp."""

    def __init__(self, *args, **options):
        super().__init__(*args, **dict(options, stamps=True, pack=False))
        self.calls = []

    def send(self, name, body, datas=(), frames=()):
        try:
            return super().send(name, body, datas, frames)
        finally:
            self.calls.append((name, self.wire, ['whole'] * len(frames)))


def kept(answer):
    """What an answer says, without its IDs, its times and its texts of the log."""
    out = {k: answer[k] for k in KEPT if k in answer}
    if 'refused' in answer:
        out['refused'] = (answer['refused']['code'], answer['refused']['again'], answer['refused']['cells'])
    if 'touch' in answer:
        out['touch'] = answer['touch']['events']
    return out


def turn_of(app, folder, t):
    """One recorded send as the app plays it: plan, ticket, confirm, and two result frames when the frame after the move was kept. Returns ([what each answer says], [(call, bytes, ways)]) or None (options that the app cannot set)."""
    fields, left = replay_client.fields_of(t)
    if left:
        return None
    raw = (folder / t.ref).read_bytes()
    if raw.startswith(b'\x89PNG'):
        raw = seam.decode(raw)[0]
    live, post = (folder / t.gate['id']).read_bytes(), (folder / t.gate['id']).with_suffix('.post.raw')
    app.start(**fields)
    if replay_client.arena(raw):
        app.read(replay_client.another(raw), fields.get('defender', 'unlisted'))
    app.calls = []
    answer = app.plan(raw)
    said, plan = [kept(answer)], answer.get('plan')
    if plan:
        said.append(kept(app.confirm(plan, lambda: live)))
        if said[-1].get('go') and post.is_file() and post.stat().st_size == len(live):
            after = post.read_bytes()
            said.append(kept(app.result(plan, after)))
            app.clock.sleep(1.05)
            said.append(kept(app.result(plan, replay_client.another(after))))   # the same picture with one other pixel: a real second capture is as large as the live frame of a confirm
    return said, [(name, size, ways) for name, size, ways in app.calls if name != 'ticket']


def sends(todo, both, own):
    import core
    few = dict(full=(('--search-ms=0', '--search-states=20000'), None))   # the path is not the matter here: every frame and every check is
    rows = []
    with tempfile.TemporaryDirectory(prefix='wire-table-') as runs:
        clock = clocks.Hand()
        with replay_client.Service(Path(runs), speeds=few, clock=clock) as service:
            new, old = Phone(service.server.server_port, service.token, clock=clock), Today(service.server.server_port, service.token, clock=clock)
            for n, (name, folder, t) in enumerate(todo):
                mine = turn_of(new, folder, t)
                if mine is None:
                    continue
                row = dict(name=name, own=folder in own, calls=mine[1], said=[s.get('refused', ['go' if s.get('go') else 'plan' if 'path' in s else 'result'])[0] for s in mine[0]])
                if both and n % both == 0:
                    theirs = turn_of(old, folder, t)
                    row.update(equal=theirs[0] == mine[0], before=theirs[1])
                rows.append(row)
                print(f'{name:<34} ' + ' | '.join(f'{call} {size / 1000:.0f} KB ({",".join(ways)})' for call, size, ways in row['calls']) + (f' | answers equal to whole frames: {row["equal"]}' if 'equal' in row else ''), flush=True)
            assert core.BASES == Phone.BASES
    return rows


def sizes(todo):
    """The frames of each recorded send as the app packs them, without a request: the planning frame alone, the live frame after it, the frame after the move after that. Each one is rebuilt with the
    function of the service (frames.unpack), byte for byte."""
    rows = []
    for name, folder, t in todo:
        raw = (folder / t.ref).read_bytes()
        if raw.startswith(b'\x89PNG'):
            raw = seam.decode(raw)[0]
        live, post = (folder / t.gate['id']).read_bytes(), (folder / t.gate['id']).with_suffix('.post.raw')
        shots = [('plan', raw), ('confirm', live)] + ([('result', post.read_bytes())] if post.is_file() and post.stat().st_size == len(live) else [])
        app, calls = Phone(1, 'no request'), []
        for number, (call, shot) in enumerate(shots, 1):
            if len(shot) != Phone.WHOLE:
                break
            entry, data = app._entry(shot)
            if entry.get('packed'):
                base = app.held.get(int(entry['base'][1:])) if 'base' in entry else None
                assert frame_heads.unpack(frame_heads.Sent(data, entry['stamp'], 'recorder', True, entry.get('base'), entry['sha256']), base) == shot, name
            calls.append((call, len(data), [app.ways[-1]]))
            app.answered([shot], [f'f{number}'], None)
        rows.append(dict(name=name, own=False, calls=calls))
    return rows


def cases(own):
    """[(name, folder, turn)]: the recorded sends of the tools (replay_client.cases), and the moves of run folders that the bridge itself wrote for the app (OWN)."""
    out = replay_client.cases()
    for folder in own:
        for t in replay_session.parse_actions(folder):
            if t.gate and (folder / t.ref).is_file() and (folder / t.gate['id']).is_file():
                out.append((f'app:{folder.name[-4:]}/{t.name}', folder, t))
    return out


def middle(values):
    v = sorted(values)
    return v[len(v) // 2], v[min(len(v) - 1, int(len(v) * 0.9))], v[-1]


def lines(files):
    rows = [row for file in files for row in json.loads(Path(file).read_text(encoding='utf-8'))]
    equal = [r['equal'] for r in rows if 'equal' in r]
    print(f'recorded sends {len(rows)} (of the app itself {sum(r["own"] for r in rows)}); played also with whole frames {len(equal)}: every answer equal {sum(equal)}, different {len(equal) - sum(equal)}')
    kinds = {}
    for r in rows:
        seen = {}
        for call, size, ways in r['calls']:
            seen[call] = seen.get(call, 0) + 1
            kinds.setdefault(f'{call} {seen[call]}' if call == 'result' else call, []).append((size, ways))
    print('| Call | Sends | Way of the frame | Whole today, KB | Order 147: median KB | 90 % | largest | ' + ' | '.join(f'upload at {speed} Mbit/s: today -> median (largest), s' for speed in LINES) + ' |')
    print('|---|---|---|---|---|---|---|' + '---|' * len(LINES))
    for kind, found in kinds.items():
        sizes = [size for size, _ in found]
        ways = {}
        for _, w in found:
            key = 'no frame' if not w else 'difference' if w[0].startswith('f') else w[0]
            ways[key] = ways.get(key, 0) + 1
        m, p, top = middle(sizes)
        today = Phone.WHOLE * max(len(w) for _, w in found)
        print(f'| {kind} | {len(found)} | {", ".join(f"{k} {v}" for k, v in ways.items())} | {today / 1000:.0f} | {m / 1000:.0f} | {p / 1000:.0f} | {top / 1000:.0f} | '
              + ' | '.join(f'{today * 8 / speed / 1e6:.2f} -> {m * 8 / speed / 1e6:.2f} ({top * 8 / speed / 1e6:.2f})' for speed in LINES) + ' |')
    return rows


# ---- the table "before": a run folder of the bridge and the log of the app -------------------------------------------------------------------

def app_events(logcat, since, until):
    """The plans and confirms of the app from its log lines: dict(kind, clock, tap, capture_ms (hide, stamp, picture), done, end, text). Times: seconds of the day on the clock of the PHONE."""
    seconds = lambda text: sum(float(x) * k for x, k in zip(text.split(':'), (3600, 60, 1)))   # noqa: E731
    events, now = [], None
    for line in Path(logcat).read_text(encoding='utf-8', errors='replace').splitlines():
        m = re.match(r'\d\d-\d\d ((\d\d:\d\d:\d\d)\.\d+).*autospinner: (.*)', line)
        if not m or not since <= m[2] < until:
            continue
        at, text = seconds(m[1]), m[3].strip()
        if text.startswith(('PLANNING', 'CHECKING')):
            kind = text.split()[0]
            if now and now['kind'] == kind and 'end' not in now and 'done' not in now:
                continue   # the same phase shown again
            now = dict(kind=kind, clock=m[2], tap=at)
            events.append(now)
        elif text.startswith('hide') and now and 'done' not in now:
            found = re.match(r'hide (\d+) ms, stamp after (\d+) ms, picture after (\d+) ms', text)
            now.update(done=at, capture=tuple(map(int, found.groups())) if found else None)
        elif now and 'end' not in now and text.startswith(('READY', 'IDLE', 'MOVING', 'STOPPED', 'WATCHING', 'UNSURE', 'CHANGED')):
            now.update(end=at, text=' '.join(text.split()[3:])[:40])
    return events


def before(logcat, run, since, until):
    """One row for each plan and confirm: what the phone measured (its own clock), what the PC measured (its own clock). Only durations on ONE clock are used; `line` is what is left of a duration
    after the parts that were measured, so it holds the upload, the way of the answer and what nobody measured."""
    rows = [json.loads(line) for line in (Path(run) / 'bridge.jsonl').read_text(encoding='utf-8').splitlines()]
    clock = lambda row: sum(float(x) * k for x, k in zip(row['time'][11:26].split(':'), (3600, 60, 1)))   # noqa: E731
    tickets, last = {}, None   # a ticket row is written at once: the time of the ticket on the clock of the PC. A confirm belongs to the last ticket before it
    for row in rows:
        if row['call'] == 'ticket':
            last = clock(row)
        elif row['call'] == 'confirm':
            tickets[id(row)], last = last, None
    mine = [r for r in rows if since <= r['time'][11:19] < until and r['call'] in ('plan', 'confirm') and r['frames']]
    events = app_events(logcat, since, until)
    kinds = dict(PLANNING='plan', CHECKING='confirm')
    print('| Phone time | Call | Frame bytes | Capture on the phone: hide, state, recorder ms | Packing ms | Picture done to answer on the phone s | Work on the PC s | Line: upload, answer, rest s | Ticket to end of checks s (the limit is 3.0) | Of that: line and wait for the ticket answer s | Answer |')
    print('|---|---|---|---|---|---|---|---|---|---|---|')
    out, at = [], 0
    for e in events:
        row = next((r for r in mine[at:] if r['call'] == kinds[e['kind']]), None)
        if row is None:
            continue
        at = mine.index(row) + 1
        answer = row['answer']
        work = (answer.get('ms') or {}).get('total')
        seen = e['end'] - e['done'] if 'end' in e and 'done' in e and e.get('text') != 'timeout' else None
        hide, stamp, picture = e.get('capture') or (None, None, None)
        age = answer.get('age_ms') / 1000 if answer.get('age_ms') is not None else (clock(row) - tickets[id(row)] if tickets.get(id(row)) is not None else None)
        said = 'go' if answer.get('go') else (answer.get('refused') or {}).get('code') or ('plan' if 'plan' in answer else '?')
        cut = e.get('text') == 'timeout'
        fields = dict(clock=e['clock'], call=row['call'], bytes=sum(f['bytes'] for f in row['frames']), capture=(hide, stamp - hide, picture - stamp) if picture is not None else None, seen=seen, work=work / 1000 if work else None,
                      line=seen - work / 1000 if seen is not None and work else None, age=age, age_line=age - work / 1000 - picture / 1000 if age is not None and work and picture else None, said=said + (' (the app gave up: timeout)' if cut else ''))
        out.append(fields)
        show = lambda v, form='{:.2f}': '-' if v is None else form.format(v)   # noqa: E731
        print(f'| {fields["clock"]} | {fields["call"]} | {fields["bytes"]:,} | {"-" if fields["capture"] is None else "{}, {}, {}".format(*fields["capture"])} | 0 (not packed) | {show(seen)} | {show(fields["work"])} | {show(fields["line"])} | '
              f'{show(age)} | {show(fields["age_line"])} | {fields["said"]} |')
    for call in ('plan', 'confirm'):
        part = [f for f in out if f['call'] == call]
        for key, name in (('line', 'line s'), ('work', 'work on the PC s'), ('age', 'ticket to end of checks s'), ('age_line', 'line inside the limit s')):
            values = [f[key] for f in part if f[key] is not None]
            if values:
                print(f'{call}: {name}: {len(values)} values, least {min(values):.2f}, median {statistics.median(values):.2f}, most {max(values):.2f}')
    print(f'{len(events)} events of the app, {len(mine)} rows of the service with a frame, {len(out)} joined')
    return out


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    p.add_argument('--before', nargs=2, metavar=('LOGCAT', 'RUN'))
    p.add_argument('--since', default='00:00:00')
    p.add_argument('--until', default='99')
    p.add_argument('--sends', action='store_true')
    p.add_argument('--sizes', action='store_true')
    p.add_argument('--own', nargs='*', type=Path, default=[], metavar='FOLDER')
    p.add_argument('--only-own', action='store_true', help='with --sends: only the run folders of --own')
    p.add_argument('--both', type=int, default=0, metavar='N')
    p.add_argument('--part', metavar='I/N')
    p.add_argument('--json', type=Path)
    p.add_argument('--lines', nargs='+', metavar='FILE')
    a = p.parse_args(argv)
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if a.before:
        before(*a.before, a.since, a.until)
        return 0
    if a.lines:
        lines(a.lines)
        return 0
    if a.sizes:
        replay_session.use_main_folder_data()
        todo = replay_client.cases()
        rows = sizes(todo[int(a.part.split('/')[0])::int(a.part.split('/')[1])] if a.part else todo)
        if a.json:
            a.json.write_text(json.dumps(rows), encoding='utf-8')
            lines([a.json])
        return 0
    if a.sends:
        import os
        replay_session.use_main_folder_data()
        if os.environ.get('TOS_REVIEW'):
            import known_states
            known_states.REVIEW = Path(os.environ['TOS_REVIEW'])
        own = [folder.resolve() for folder in a.own]
        todo = [c for c in cases(own) if not a.only_own or c[1] in own]
        if a.part:
            todo = todo[int(a.part.split('/')[0])::int(a.part.split('/')[1])]
        rows = sends(todo, a.both, own)
        if a.json:
            a.json.write_text(json.dumps(rows), encoding='utf-8')
        lines([a.json]) if a.json else None
        return 0
    p.error('one of --before, --sends, --sizes, --lines')
    return 2


if __name__ == '__main__':
    sys.exit(main())
