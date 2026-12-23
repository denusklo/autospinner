"""Work order 120: play recorded sends against the service, as the app would (HTTP, one open connection, the frames as bytes), and compare. No phone, no adb.

    python bridge/replay_client.py [--kind spin|typed] [--part I/N] [--only TEXT] [--json FILE]   the table: the path of today against the path that was sent, and the gate on the recorded live capture
    python bridge/replay_client.py --time [--boards 20] [--cold] [--search-ms N]   the time of every stage of plan and confirm
    python bridge/replay_client.py --session FOLDER                          a run folder of the bridge itself, move by move

The recordings are the run folders under phone/screenshots of the main folder (read only). A recorded send is a guarded drag whose reference frame and gate capture were
kept: `spin` = planned by the tool with recorded options, `typed` = a plan that a person made (its options are not in the log). A search gets a fixed number of
states and no time limit, so the table is the same on every run of one machine. --time uses the search time of the service instead.
"""
import argparse
from collections import Counter
import http.client
import json
import os
from pathlib import Path
import re
import statistics
import sys
import tempfile
import threading
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import seam  # noqa: E402  (the import path of the tools)
import replay_session  # noqa: E402

DEVICE = dict(awake=True, game_foreground=True, display='1080x2340')
RUNS = [*replay_session.SESSIONS, 'gods-night/b', 'yz-1217']


class App:
    """What the phone app does: one connection that stays open, frames after one line of JSON."""

    def __init__(self, port, token, host='127.0.0.1'):
        self.http, self.token, self.session = http.client.HTTPConnection(host, port, timeout=120), token, None

    def post(self, name, body, frames=()):
        body = dict(body, **({'session': self.session} if self.session and name != 'session/start' else {}), **({'frames': [len(f) for f in frames]} if frames else {}))
        self.http.request('POST', '/v1/' + name, json.dumps(body).encode() + b'\n' + b''.join(frames), {'X-Bridge-Token': self.token})
        reply = self.http.getresponse()
        answer = json.loads(reply.read())
        if reply.status != 200:
            raise ValueError(f'{reply.status} {answer}')
        return answer

    def start(self, **fields):
        self.session = None
        self.session = self.post('session/start', dict(dict(mode='preview'), **fields))['session']

    def plan(self, *frames, **fields):
        """FRAMES: bytes, or nothing and frame=ID of the last settled result frame."""
        return self.post('plan', dict(dict(device=DEVICE), **fields), frames)

    def confirm(self, plan, capture, **fields):
        """Ticket first, then the capture (CAPTURE is called after the ticket), then the frame."""
        ticket = self.post('ticket', dict(plan=plan))
        if 'refused' in ticket:
            return ticket
        began = time.monotonic()
        frame = capture()
        return self.post('confirm', dict(dict(plan=plan, ticket=ticket['ticket'], device=DEVICE, captured_ms_ago=round((time.monotonic() - began) * 1000)), **fields), [frame])

    def result(self, plan, frame, touch='sent'):
        return self.post('result', dict(plan=plan, touch=touch), [frame] if frame else ())


class Service:
    """A service in this process, on a free port of 127.0.0.1, with its run folders in RUNS."""

    def __init__(self, runs, **options):
        import core
        import server
        self.bridge = core.Bridge(runs, **options)
        self.token = 'replay-' + 'x' * 24
        self.server = server.Server('127.0.0.1', 0, self.token, self.bridge)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def app(self):
        return App(self.server.server_port, self.token)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.server.shutdown()
        self.server.server_close()
        self.bridge.close()


def cases():
    """[(name, folder, turn)] of the recorded sends with both captures."""
    out = []
    for run in RUNS:
        try:
            folder = replay_session.resolve(run)
        except ValueError:
            continue
        for t in replay_session.parse_actions(folder):
            if t.gate and t.ref and (folder / t.ref).is_file() and (folder / t.gate['id']).is_file():
                out.append((f'{run}/{t.name}', folder, t))
    return out


def fields_of(turn):
    """(fields of the session, options that the app cannot set) of the recorded options."""
    import rules
    flags, fields, left = {}, {}, []
    for option in turn.options if turn.kind == 'spin' else ():
        key, _, value = option.partition('=')
        if key in rules.FLAGS:
            flags[key] = value
        elif key in ('--team', '--defender'):
            fields[key[2:]] = value
        elif key == '--arena':
            fields['arena'] = True
        else:
            left.append(option)
    return dict(fields, flags=flags), left


def letters(rows):
    return [''.join(replay_session.LETTER.get(re.sub(r'\W+$', '', c), '?') for c in row) for row in rows or []]


def why_other(turn, old_text, old, new):
    """Why the path is not the one that was sent, from what the logs say."""
    if turn.kind == 'drag':
        return 'typed plan: a person chose the target, the options are not in the log'
    options = {o.partition('=')[0] for o in turn.options}
    if options & {'--beam', '--max-path'}:
        return 'the old search with a fixed beam; today it goes on from there'
    if 'LADDER_WORK' not in old_text and 'POLICY' not in old_text:
        return 'older solver (before the ladder and the combo policy)'
    return 'newer solver, or another amount of work (then 8 s, here a fixed number of states)'


def from_zero(bridge, live):
    """True when the gate with the kept check of the planning frame and the gate from zero say the same about the raw LIVE frame."""
    import seam
    plan = bridge.session.plan
    raw = seam.decode(live)[0]
    said = []
    for call in (plan['call'], {k: v for k, v in plan['call'].items() if k != 'kept'}):
        verdict, text = bridge.seam.execute(call, raw, time.monotonic(), time.time_ns(), run=bridge.session.folder / 'early')
        said.append((verdict, None if verdict == 'go' else text))
    return said[0] == said[1] or (said[1][1] or '').startswith('GuardRefusal: Capture age')   # from zero the check of the planning frame is in the age


def one(app, name, folder, turn, bridge=None):
    row = dict(name=name, kind='spin' if turn.kind == 'spin' else 'typed', live=replay_session.live_state(turn))
    fields, left = fields_of(turn)
    if left:
        return dict(row, plan='not asked', why='options that the app cannot set: ' + ' '.join(left))
    raw = (folder / turn.ref).read_bytes()
    old_text = (folder / turn.plan).read_text(encoding='utf-8-sig', errors='replace') if (folder / turn.plan).is_file() else ''
    old = replay_session.plan_facts(old_text)
    app.start(**fields)
    answer = app.plan(raw)
    if 'plan' not in answer:
        refused = answer.get('refused') or dict(code='frames_needed', text=str(answer.get('need')))
        return dict(row, plan='refused', code=refused['code'], why=refused['text'])
    path = [f'{x},{y}' for x, y in old['path'] or []]
    then = letters(old['rows'])
    row.update(plan='equal' if path == answer['path'] else 'different', combos=f'{old["solve"].get("first", "?")}/{old["solve"].get("combos", "?")} -> {answer["first_batch"]["combos"]}/{answer["combos"]}',
               cells=sum(a != b for x, y in zip(then, answer['board']) for a, b in zip(x, y) if a != '?') if then else None, ms=answer['ms'])
    if row['plan'] == 'different':
        row['why'] = why_other(turn, old_text, old, answer)
    if bridge:
        row['from_zero'] = from_zero(bridge, (folder / turn.gate['id']).read_bytes())
    gate = app.confirm(answer['plan'], lambda: (folder / turn.gate['id']).read_bytes())
    row.update(confirm='pass' if gate.get('go') else 'refuse', gate_ms=gate.get('ms'), age=gate.get('age_ms'))
    if not gate.get('go'):
        row.update(gate_code=gate['refused']['code'], gate_why=gate['refused']['text'])
        if turn.kind == 'drag' and gate['refused']['code'] == 'board_changed':
            import drag
            bad = drag.changed_cells(drag.read_board(folder / turn.ref), drag.read_board(folder / turn.gate['id']))
            row['gate_note'] = 'the compare of drag.py alone passes' if not bad else 'the compare of drag.py refuses too'
    return row


def line(row):
    parts = [row['name'], row['kind'], 'live=' + row['live'], 'plan ' + row['plan'] + (f' [{row["code"]}]' if 'code' in row else '')]
    parts += [f'combos {row["combos"]}'] if 'combos' in row else []
    parts += [f'BOARD DIFFERS in {row["cells"]} cells'] if row.get('cells') else []
    parts += [f'confirm {row["confirm"]}' + (f' [{row["gate_code"]}] {row["gate_why"][:140]} {row.get("gate_note", "")}' if 'gate_code' in row else f' age {row["age"]} ms')] if 'confirm' in row else []
    parts += ['THE GATE FROM ZERO SAYS ANOTHER THING'] if row.get('from_zero') is False else []
    return ' | '.join(parts + ([row['why'][:200]] if 'why' in row else []))


def summary(rows):
    out = []
    for kind in ('spin', 'typed'):
        mine = [r for r in rows if r['kind'] == kind]
        if mine:
            out.append(f'{kind}: {len(mine)} recorded sends; plan ' + ', '.join(f'{k} {n}' for k, n in Counter(r['plan'] for r in mine).most_common()))
            out += [f'  refused: {n} {code}' for code, n in Counter(r['code'] for r in mine if 'code' in r).most_common()]
            out += [f'  confirm {a} where the live send was {b}: {n}' for (a, b), n in sorted(Counter((r['confirm'] + (f' [{r["gate_code"]}]' if 'gate_code' in r else ''), r['live']) for r in mine if 'confirm' in r).items())]
            out.append(f'  the gate from zero says the same: {sum(r.get("from_zero") is True for r in mine)} of {sum("from_zero" in r for r in mine)}')
            out.append(f'  boards read differently from the recorded plan: {sum(bool(r.get("cells")) for r in mine)}')
    return '\n'.join(out)


STAGES = ('decode', 'read', 'solve', 'check', 'gate', 'text')


def times(app, boards):
    """The time of plan and confirm on BOARDS recorded sends that get a plan and a GO, spread over the recordings."""
    rows, seen = [], cases()
    order = [seen[i] for start in range(7) for i in range(start, len(seen), 7)]
    for name, folder, turn in order:
        if len(rows) == boards:
            break
        fields, left = fields_of(turn)
        if left or turn.kind != 'spin':
            continue
        fields['flags'].pop('--beam', None), fields['flags'].pop('--max-path', None)
        app.start(**fields)
        raw, live = (folder / turn.ref).read_bytes(), (folder / turn.gate['id']).read_bytes()
        t0 = time.perf_counter()
        answer = app.plan(raw)
        t1 = time.perf_counter()
        if 'plan' not in answer:
            continue
        ticket = app.post('ticket', dict(plan=answer['plan']))['ticket']
        t2 = time.perf_counter()
        gate = app.post('confirm', dict(plan=answer['plan'], ticket=ticket, device=DEVICE, captured_ms_ago=0), [live])
        t3 = time.perf_counter()
        if gate.get('go'):
            rows.append(dict(name=name, plan=answer['ms'], wall_plan=(t1 - t0) * 1000, confirm=gate['ms'], wall_confirm=(t3 - t2) * 1000, combos=answer['combos'], first=answer['first_batch']['combos']))
            print(f'{name:<24} plan ' + ' '.join(f'{s} {answer["ms"].get(s, 0):.0f}' for s in STAGES[:5]) + f' = {(t1 - t0) * 1000:.0f} ms | confirm decode {gate["ms"]["decode"]:.0f} gate {gate["ms"]["gate"]:.0f} = {(t3 - t2) * 1000:.0f} ms'
                  f' | first {rows[-1]["first"]} combos {rows[-1]["combos"]}', flush=True)
    middle = lambda values: f'{statistics.median(values):.0f} (worst {max(values):.0f})'   # noqa: E731
    print(f'MEDIAN of {len(rows)} boards, ms (worst): plan ' + ', '.join(f'{s} {middle([r["plan"].get(s, 0) for r in rows])}' for s in STAGES[:5]) + f', on the wire {middle([r["wall_plan"] - r["plan"]["total"] for r in rows])}, WHOLE {middle([r["wall_plan"] for r in rows])}')
    print('confirm ' + ', '.join(f'{s} {middle([r["confirm"].get(s, 0) for r in rows])}' for s in ('decode', 'gate')) + f', on the wire {middle([r["wall_confirm"] - r["confirm"]["total"] for r in rows])}, WHOLE {middle([r["wall_confirm"] for r in rows])}'
          f' | mean first batch {statistics.mean(r["first"] for r in rows):.2f}, combos {statistics.mean(r["combos"] for r in rows):.2f}')
    return rows


def results(app, runs=('sat-1212/b1', 'sat-1212/b2', 'sat-1212/b3', 'sat-1212/b4', 'sat-1212/b5')):
    """What `result` says on the kept frame about 9 s after each sent move (NAME.png), in auto-wave, against the wave of the NEXT sent move of the run (the names say it: w2m1)."""
    rows = []
    for run in runs:
        folder = replay_session.resolve(run)
        sent = [t for t in replay_session.parse_actions(folder) if t.gate and not t.dry and replay_session.live_state(t) in ('played', 'uncertain') and re.match(r'w\d', t.name)]
        for t, after in zip(sent, sent[1:] + [None]):
            wave, following = re.match(r'w(\d+)', t.name)[1], re.match(r'w(\d+)', after.name)[1] if after else 'end'
            image, fields = folder / f'{t.name}.png', fields_of(t)[0]
            if not image.is_file():
                continue
            fields['flags'].pop('--total-combos', None)
            app.start(**fields)
            plan = app.plan((folder / t.ref).read_bytes())
            go = app.confirm(plan['plan'], lambda: (folder / t.gate['id']).read_bytes()) if 'plan' in plan else plan
            if not go.get('go'):
                print(f'{run}/{t.name}: no GO: {(go.get("refused") or go)}')
                continue
            app.result(plan['plan'], image.read_bytes())
            time.sleep(1.05)
            said = app.result(plan['plan'], image.read_bytes())
            truth = 'same wave' if following == wave else f'next move is in wave {following}'
            rows.append((said['wave'], said['sub_wave'], truth))
            print(f'{run}/{t.name:<6} wave {said["wave"]:<8} sub-wave {said["sub_wave"]:<8} settled {said["settled"]} | {truth} | {"; ".join(said["why"])}', flush=True)
    print(Counter(rows))
    return rows


def own_session(app, folder):
    """Replay a run folder that the bridge wrote: every plan with its frames, the live frame and the last frame after the move."""
    turns, head = replay_session.parse_actions(folder), json.loads((folder / 'bridge.jsonl').read_text(encoding='utf-8').splitlines()[0])
    print('recorded session:', json.dumps(head['request'], ensure_ascii=False))
    for t in turns:
        if (folder / t.ref).is_file():
            print(line(one(app, f'{folder.name}/{t.name}', folder, t)) if t.gate and (folder / t.gate['id']).is_file() else f'{t.name}: no live frame was kept')


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    p.add_argument('--part', metavar='I/N')
    p.add_argument('--only', metavar='TEXT')
    p.add_argument('--kind', choices=['spin', 'typed'])
    p.add_argument('--states', type=int, default=replay_session.WORK_STATES, help='the work of one search; a small number is enough for typed plans, whose path is not comparable')
    p.add_argument('--json', type=Path)
    p.add_argument('--time', action='store_true')
    p.add_argument('--boards', type=int, default=20)
    p.add_argument('--cold', action='store_true', help='every node call starts a new process, as the tools do')
    p.add_argument('--search-ms', type=int, default=2000)
    p.add_argument('--results', action='store_true', help='the wave and HP bar answers on the kept frames after a move')
    p.add_argument('--session', type=Path, metavar='FOLDER')
    a = p.parse_args(argv)
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    replay_session.use_main_folder_data()
    if os.environ.get('TOS_REVIEW'):   # a builder worktree has no saved answers of the user
        import known_states
        known_states.REVIEW = Path(os.environ['TOS_REVIEW'])
    with tempfile.TemporaryDirectory(prefix='bridge-replay-') as runs, Service(Path(runs), warm=not a.cold, search=(f'--search-ms={a.search_ms}',) if a.time else ('--search-ms=0', f'--search-states={a.states}')) as service:
        app = service.app()
        if a.time:
            times(app, a.boards)
            return 0
        if a.results:
            results(app)
            return 0
        if a.session:
            own_session(app, a.session)
            return 0
        rows, todo = [], [c for c in cases() if (not a.only or a.only in c[0]) and a.kind in (None, 'spin' if c[2].kind == 'spin' else 'typed')]
        if a.part:
            i, n = map(int, a.part.split('/'))
            todo = todo[i::n]
        for case in todo:
            rows.append(one(app, *case, bridge=service.bridge))
            print(line(rows[-1]), flush=True)
        print(summary(rows))
        if a.json:
            a.json.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding='utf-8')
    return 0


if __name__ == '__main__':
    sys.exit(main())
