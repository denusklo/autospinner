"""Work orders 120 and 122: play recorded sends against the service, as the app would (HTTP, one open connection, the frames as bytes), and compare. No phone, no adb.

    python bridge/replay_client.py [--kind spin|typed] [--part I/N] [--only TEXT] [--json FILE]   the table: the path of today against the path that was sent, and the gate on the recorded live capture
    python bridge/replay_client.py --speeds [--part I/N]                     the two searches of the service (full, fast) on every recorded tool send: equal, weaker, time
    python bridge/replay_client.py --waves [--part I/N]                      every recorded arena battle: where spin.sh and the service ask for a read, and their wave signals
    python bridge/replay_client.py --time [--boards 20] [--cold] [--speed fast]   the time of every stage of plan and confirm
    python bridge/replay_client.py --sizes [--part I/N]                      frames as differences: the bytes on the wire for the recorded planning and live frames, and for native pictures
    python bridge/replay_client.py --session FOLDER                          a run folder of the bridge itself, move by move

The recordings are the run folders under phone/screenshots of the main folder (read only). A recorded send is a guarded drag whose reference frame and gate capture were
kept: `spin` = planned by the tool with recorded options, `typed` = a plan that a person made (its options are not in the log). A search gets a fixed number of
states and no time limit, so the table is the same on every run of one machine. --speeds and --time use the searches that `server.py` starts.
"""
import argparse
from collections import Counter
import contextlib
from hashlib import sha256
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
import clock as clocks  # noqa: E402
import frames as frame_heads  # noqa: E402
import replay_session  # noqa: E402

DEVICE = dict(awake=True, game_foreground=True, display='1080x2340')
RUNS = [*replay_session.SESSIONS, 'gods-night/b', 'yz-1217']


def another(frame, mark=1):
    """FRAME (the bytes of a recorded frame) as a second capture of the same screen: raw bytes with another first pixel (a corner of the HUD that no reader uses). The service takes no picture twice."""
    out = bytearray(seam.decode(frame)[0])
    out[:3] = bytes((out[0] ^ mark, out[1], out[2]))
    return bytes(out)


class Taken(bytes):
    """The bytes of a capture with the time stamp of its start (ns, the steady clock of the phone)."""
    stamp = None


def taken(data, stamp):
    out = Taken(data)
    out.stamp = stamp
    return out


class App:
    """What the phone app does: one connection that stays open, frames after one line of JSON. STAMPS: each frame has the time stamp of its capture and its format; without them (a bare size) the service takes no frame for a plan. PACK: a frame is sent as the difference to the
    newest frame of the same size that the service has (or packed alone). CLOCK: the steady clock of the phone (clock.py): the time stamps and the age of a picture come from it."""

    def __init__(self, port, token, host='127.0.0.1', stamps=True, pack=False, clock=None):
        self.http, self.token, self.session, self.touch_ms = http.client.HTTPConnection(host, port, timeout=120), token, None, 0
        self.clock = clock or clocks.Steady()
        self.stamps, self.pack, self.sent, self.wire = stamps, pack, {}, 0   # sent: ID -> bytes of the frames that the service can have; wire: bytes of the last request

    def _entry(self, frame):
        """(entry of `frames`, bytes in the body) of one frame."""
        if not self.stamps:
            return len(frame), frame
        kind = {540 * 1170 * 3: 'recorder', 16 + 1080 * 2340 * 4: 'screencap'}.get(len(frame), 'png')
        entry, data = dict(stamp=getattr(frame, 'stamp', None) or self.clock.stamp(), format=kind), frame
        if self.pack and kind != 'png':
            base = next((name for name in reversed(self.sent) if len(self.sent[name]) == len(frame)), None)
            data = frame_heads.pack(frame, self.sent.get(base))
            entry.update(packed=True, sha256=sha256(frame).hexdigest(), **({'base': base} if base else {}))
        return dict(entry, bytes=len(data)), data

    def post(self, name, body, frames=()):
        entries = [self._entry(f) for f in frames]
        body = dict(body, **({'session': self.session} if self.session and name != 'session/start' else {}), **({'frames': [e for e, _ in entries]} if frames else {}))
        return self.send(name, body, [data for _, data in entries], frames)

    def send(self, name, body, datas=(), frames=()):
        data = json.dumps(body).encode() + b'\n' + b''.join(datas)
        self.wire = len(data)
        self.http.request('POST', '/v1/' + name, data, {'X-Bridge-Token': self.token})
        reply = self.http.getresponse()
        answer = json.loads(reply.read())
        if reply.status != 200:
            raise ValueError(f'{reply.status} {answer}')
        if (answer.get('refused') or {}).get('code') in ('base_gone', 'bad_frame'):
            self.sent = {}   # the next frame goes whole
        else:
            self.sent.update(zip(answer.get('frame_ids', ()), frames))
        while len(self.sent) > 4:
            self.sent.pop(next(iter(self.sent)))
        return answer

    def start(self, **fields):
        self.session, self.sent = None, {}
        self.session = self.post('session/start', dict(dict(mode='preview'), **fields))['session']

    def read(self, frame, defender='unlisted', step='same', **fields):
        """The read step of the arena: the user read the text of the enemy, closed the dialog, and FRAME shows the settled battle screen."""
        return self.post('session/wave', dict(dict(step=step, defender=defender, device=DEVICE), **fields), [frame])

    def plan(self, *frames, **fields):
        """FRAMES: bytes, or nothing and frame=ID of the last settled result frame."""
        return self.post('plan', dict(dict(device=DEVICE), **fields), frames)

    def confirm(self, plan, capture, **fields):
        """Ticket first, then the capture (CAPTURE is called after the ticket), then the frame."""
        ticket = self.post('ticket', dict(plan=plan))
        if 'refused' in ticket:
            return ticket
        began, stamp = self.clock.monotonic(), self.clock.stamp()
        frame = capture()
        frame = taken(frame, getattr(frame, 'stamp', None) or stamp) if self.stamps else frame
        answer = self.post('confirm', dict(dict(plan=plan, ticket=ticket['ticket'], device=DEVICE, captured_ms_ago=round((self.clock.monotonic() - began) * 1000)), **fields), [frame])
        self.touch_ms = answer['touch']['ms'] + 40 if answer.get('go') else 0   # the drags over USB took about 45 ms more than their list
        return answer

    def result(self, plan, frame, touch='sent', **fields):
        return self.post('result', dict(dict(plan=plan, touch=touch, **({'down_to_up_ms': self.touch_ms} if frame else {})), **fields), [frame] if frame else ())


class Service:
    """A service in this process, on a free port of 127.0.0.1, with its run folders in RUNS. With clock=clock.Hand() the service and its apps share a clock that the caller moves."""

    def __init__(self, runs, **options):
        import core
        import server
        self.bridge = core.Bridge(runs, **options)
        self.token = 'replay-' + 'x' * 24
        self.server = server.Server('127.0.0.1', 0, self.token, self.bridge)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def app(self, **options):
        return App(self.server.server_port, self.token, **dict(dict(clock=self.bridge.clock), **options))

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


def arena(raw):
    """True when a recorded frame shows the arena: the first wave needs its read step there."""
    import wave_change
    return wave_change.arena_seen(seam.decode(raw)[1])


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
        verdict, text = bridge.seam.execute(call, raw, bridge.clock.monotonic(), time.time_ns(), run=bridge.session.folder / 'early')
        said.append((verdict, None if verdict == 'go' else text))
    return said[0] == said[1] or (said[1][1] or '').startswith('GuardRefusal: Capture age')   # from zero the check of the planning frame is in the age


def one(app, name, folder, turn, bridge=None):
    row = dict(name=name, kind='spin' if turn.kind == 'spin' else 'typed', live=replay_session.live_state(turn))
    fields, left = fields_of(turn)
    if left:
        return dict(row, plan='not asked', why='options that the app cannot set: ' + ' '.join(left))
    raw = (folder / turn.ref).read_bytes()
    if raw.startswith(b'\x89PNG'):   # 218 planning frames of the recorder were kept as PNG: the same pixels, as the app sends them
        raw = seam.decode(raw)[0]
    old_text = (folder / turn.plan).read_text(encoding='utf-8-sig', errors='replace') if (folder / turn.plan).is_file() else ''
    old = replay_session.plan_facts(old_text)
    app.start(**fields)
    if arena(raw):
        read = app.read(another(raw), fields.get('defender', 'unlisted'))
        row['read'] = 'refused' not in read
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
    row.update(confirm='pass' if gate.get('go') else 'refuse', gate_ms=gate.get('ms'), age=gate.get('age_ms'), same_pixels=gate.get('same_pixels'), wire=app.wire)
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
            out.append(f'  the answer for the planning frame was used again (same pixels): {sum(r.get("same_pixels") is True for r in mine)} of {sum(r.get("confirm") == "pass" for r in mine)} GO')
            out.append(f'  boards read differently from the recorded plan: {sum(bool(r.get("cells")) for r in mine)}')
    return '\n'.join(out)


STAGES = ('decode', 'read', 'solve', 'check', 'gate', 'gate_ahead')


def times(app, boards, only=''):
    """The time of plan and confirm on BOARDS recorded sends that get a plan and a GO, spread over the recordings (or on the sends that ONLY names, joined by commas)."""
    rows, seen = [], cases()
    order = [seen[i] for start in range(7) for i in range(start, len(seen), 7)]
    if only:
        order = [c for c in order if c[0] in only.split(',')]
    for name, folder, turn in order:
        if len(rows) == boards:
            break
        fields, left = fields_of(turn)
        if left or turn.kind != 'spin':
            continue
        fields['flags'].pop('--beam', None), fields['flags'].pop('--max-path', None)
        app.start(**fields)
        raw, live = (folder / turn.ref).read_bytes(), (folder / turn.gate['id']).read_bytes()
        if arena(raw):
            app.read(another(raw))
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
            rows.append(dict(name=name, plan=answer['ms'], wall_plan=(t1 - t0) * 1000, confirm=gate['ms'], wall_confirm=(t3 - t2) * 1000, combos=answer['combos'], first=answer['first_batch']['combos'], same=gate.get('same_pixels')))
            print(f'{name:<24} plan ' + ' '.join(f'{s} {answer["ms"].get(s, 0):.0f}' for s in STAGES) + f' = {(t1 - t0) * 1000:.0f} ms | confirm decode {gate["ms"]["decode"]:.0f} gate {gate["ms"]["gate"]:.0f} = {(t3 - t2) * 1000:.0f} ms'
                  f' | first {rows[-1]["first"]} combos {rows[-1]["combos"]}{" | same pixels" if rows[-1]["same"] else ""}', flush=True)
    times_summary(rows)
    return rows


def times_summary(rows):
    middle = lambda values: f'{statistics.median(values):.0f} (worst {max(values):.0f})'   # noqa: E731
    print(f'MEDIAN of {len(rows)} boards, ms (worst): plan ' + ', '.join(f'{s} {middle([r["plan"].get(s, 0) for r in rows])}' for s in STAGES) + f', on the wire {middle([r["wall_plan"] - r["plan"]["total"] for r in rows])}, WHOLE {middle([r["wall_plan"] for r in rows])}')
    print('confirm ' + ', '.join(f'{s} {middle([r["confirm"].get(s, 0) for r in rows])}' for s in ('decode', 'gate')) + f', on the wire {middle([r["wall_confirm"] - r["confirm"]["total"] for r in rows])}, WHOLE {middle([r["wall_confirm"] for r in rows])}'
          f' | mean first batch {statistics.mean(r["first"] for r in rows):.2f}, combos {statistics.mean(r["combos"] for r in rows):.2f}, same pixels {sum(bool(r["same"]) for r in rows)}')


def results(app, runs=('sat-1212/b1', 'sat-1212/b2', 'sat-1212/b3', 'sat-1212/b4', 'sat-1212/b5')):
    """What `result` says on the kept frame about 9 s after each sent move (NAME.png), against the wave of the NEXT sent move of the run (the names say it: w2m1).
    The session is a PREVIEW session (App.start gives `mode='preview'`; review 126: an older text said auto-wave): the wave answer and the HP-bar answer are the same in both modes,
    but `auto` is null in preview, so `may_continue` prints None on every line. The stop of auto-wave is not replayed here (test_bridge.py AutoWave has it on fixture frames).
    Work order 126: `--runs A,B` names other run folders (a boss with two HP bars: preset-run/s4/b); a move whose name has no wave is replayed too, and the line shows the HP bars."""
    rows = []
    for run in runs:
        folder = replay_session.resolve(run)
        named = all(re.match(r'w\d', t.name) for t in replay_session.parse_actions(folder) if t.kind == 'spin')
        sent = [t for t in replay_session.parse_actions(folder) if t.gate and not t.dry and replay_session.live_state(t) in ('played', 'uncertain') and (re.match(r'w\d', t.name) or (not named and t.kind == 'spin'))]
        for t, after in zip(sent, sent[1:] + [None]):
            wave, following = (re.match(r'w(\d+)', t.name)[1], re.match(r'w(\d+)', after.name)[1] if after else 'end') if named else ('?', '?')
            image, fields = folder / f'{t.name}.png', fields_of(t)[0]
            if not image.is_file():
                continue
            fields['flags'].pop('--total-combos', None)
            app.start(**fields)
            if arena((folder / t.ref).read_bytes()):
                app.read(another((folder / t.ref).read_bytes()))
            plan = app.plan((folder / t.ref).read_bytes())
            go = app.confirm(plan['plan'], lambda: (folder / t.gate['id']).read_bytes()) if 'plan' in plan else plan
            if not go.get('go'):
                print(f'{run}/{t.name}: no GO: {(go.get("refused") or go)}')
                continue
            app.result(plan['plan'], image.read_bytes())
            app.clock.sleep(1.05)
            said = app.result(plan['plan'], another(image.read_bytes()))
            truth = 'the name has no wave' if not named else 'same wave' if following == wave else f'next move is in wave {following}'
            rows.append((said['wave'], said['sub_wave'], truth))
            print(f'{run}/{t.name:<6} wave {said["wave"]:<8} sub-wave {said["sub_wave"]:<8} settled {said["settled"]} | {truth} | HP bars {plan.get("enemy_hp")} -> {said.get("enemy_hp")} | may_continue {(said.get("auto") or {}).get("may_continue")} | {"; ".join(said["why"])}', flush=True)
    print(Counter(rows))
    return rows


def speeds(app, todo):
    """The plan of each recorded tool send with `full` and with `fast`, as a session of the real service gets it."""
    rows = []
    for name, folder, t in todo:
        fields, left = fields_of(t)
        if left or t.kind != 'spin':
            continue
        fields['flags'].pop('--beam', None), fields['flags'].pop('--max-path', None)
        raw, row = (folder / t.ref).read_bytes(), dict(name=name, policy=not set(fields['flags']) & {'--first-combos', '--first-attr-combos', '--first-runes', '--total-combos'})
        for speed in ('full', 'fast'):
            app.start(speed=speed, **fields)
            if arena(raw):
                app.read(another(raw), fields.get('defender', 'unlisted'))
            t0 = time.perf_counter()
            answer = app.plan(raw)
            wall = round(time.perf_counter() - t0, 2)
            if 'plan' in answer:
                bad = [k for k, v in answer['results'].items() if not replay_session.result_ok(v)]
                row[speed] = dict(first=answer['first_batch']['combos'], combos=answer['combos'], moves=answer['moves'], s=wall, bad=bad, path=answer['path'], ran=answer['search']['ran'], cut=answer['search']['cut_by_time'])
            else:
                row[speed] = dict(refused=(answer.get('refused') or dict(code='frames_needed'))['code'], s=wall)
        a, b = row['full'], row['fast']
        if 'refused' in a or 'refused' in b:
            row['said'] = 'refused both' if a.get('refused') == b.get('refused') else 'REFUSED ONE'
        else:
            x, y = (a['combos'], a['first']), (b['combos'], b['first'])
            row['said'] = 'equal' if x == y else 'fast weaker' if y < x else 'fast stronger'
        rows.append(row)
        show = lambda r: f'refused {r["refused"]} {r["s"]} s' if 'refused' in r else f'{r["first"]}/{r["combos"]} moves {r["moves"]} {r["s"]} s{" CUT" if r["cut"] else ""}{" [" + r["ran"] + "]" if " " in r["ran"] else ""}{" RULE MISSED " + str(r["bad"]) if r["bad"] else ""}'   # noqa: E731
        print(f'{name:<22} {"policy" if row["policy"] else "typed ":<7} full {show(a)} | fast {show(b)} | {row["said"]}', flush=True)
    return rows


def speeds_summary(rows):
    for title, mine in (('all', rows), ('combo policy', [r for r in rows if r['policy']]), ('typed target', [r for r in rows if not r['policy']])):
        both = [r for r in mine if 'refused' not in r['said'].lower()]
        if both:
            print(f'{title}: {len(mine)} boards {dict(Counter(r["said"] for r in mine))}')
            for s in ('full', 'fast'):
                v = [r[s] for r in both]
                print(f'  {s}: mean first {statistics.mean(r["first"] for r in v):.2f}, mean combos {statistics.mean(r["combos"] for r in v):.2f}, plan s median {statistics.median(r["s"] for r in v):.1f} worst {max(r["s"] for r in v):.1f}, '
                      f'cut by time {sum(r["cut"] for r in v)}, second search {sum(" " in r["ran"] for r in v)}, rule missed {sum(bool(r["bad"]) for r in v)}')
            print(f'  weaker although fast says it was not cut: {sum(r["said"] == "fast weaker" and not r["fast"]["cut"] for r in both)}')


def sizes(todo):
    """Bytes of a whole frame, packed alone and as a difference, each rebuilt byte for byte. Pairs: planning frame -> live frame of a send (recorder), live frame -> last frame after the move (recorder), and
    two native pictures of the same board that were taken at most 30 s apart (as raw `screencap` bytes)."""
    import cv2
    import reduced_table

    def native(path):
        return seam.SCREENCAP + cv2.cvtColor(cv2.imread(str(path)), cv2.COLOR_BGR2RGBA).tobytes()
    found = {}

    def add(kind, base, frame):
        t0 = time.perf_counter()
        packed = frame_heads.pack(frame, base)
        t1 = time.perf_counter()
        sent = frame_heads.Sent(packed, 1, 'recorder' if len(frame) == 1895400 else 'screencap', True, 'f1', sha256(frame).hexdigest())
        t2 = time.perf_counter()
        assert frame_heads.unpack(sent, base) == frame
        found.setdefault(kind, []).append((len(frame), len(frame_heads.pack(frame)), len(packed), len(frame_heads.pack(frame, base, 6)), (t1 - t0) * 1000, (time.perf_counter() - t2) * 1000))
    folders = {}
    for _, folder, t in todo:
        ref, live = (folder / t.ref).read_bytes(), (folder / t.gate['id']).read_bytes()
        if len(ref) == len(live):   # a few planning frames were kept as PNG
            add('planning -> live frame, recorder', ref, live)
        post = (folder / t.gate['id']).with_suffix('.post.raw')
        if post.is_file() and post.stat().st_size == len(live):
            add('live -> frame after the move, recorder', live, post.read_bytes())
        folders[folder] = folder
    for folder in folders:
        natives = reduced_table.files(folder)[1]
        near = [(one, two) for (a, one), (b, two) in zip(natives, natives[1:]) if b - a <= 30]
        for one, two in near[::1 + len(near) // 16]:   # at most 16 pairs of a folder
            x, y = native(one), native(two)
            with contextlib.suppress(seam.BadFrame):
                if x != y and reduced_table.same_board(*(drag_board(d) for d in (x, y))):
                    add('two native pictures of one board, screencap', x, y)
    sizes_summary(found)
    return found


def sizes_summary(found):
    middle = lambda v, scale=1: f'median {statistics.median(v) / scale:.0f}, 90% {sorted(v)[int(len(v) * 0.9)] / scale:.0f}, worst {max(v) / scale:.0f}'   # noqa: E731
    for kind, rows in found.items():
        whole, alone, difference, slow, pack_ms, unpack_ms = zip(*rows)
        print(f'{kind}: {len(rows)} pairs, all rebuilt; KB: whole {whole[0] / 1000:.0f}; packed alone {middle(alone, 1000)}; difference {middle(difference, 1000)}; difference with level 6 {middle(slow, 1000)}'
              f' | ms on this PC: pack {middle(pack_ms)}, rebuild and check {middle(unpack_ms)}')


def drag_board(data):
    import drag
    return drag.board(seam.decode(data)[1])


BATTLES = [*(f'arena-1215/b{i}' for i in range(1, 11)), *(f'arena-1216/b{i}' for i in range(1, 6)), *(f'arena-1217/b{i}' for i in range(1, 6)), *(f'sat-1212/b{i}' for i in range(1, 6))]


def waves(service, app, battles):
    """The arena battles of review 118 whose moves name their wave (w3m1): each spin.sh move in turn, in the tools and in the service, each with its own run folder.

    The tools: spin_one.capture_gate (the gate of spin.sh, no option typed: the arena default and, work order 126, the capture against the last judged frame) on the planning capture; status.build with the run folder on the frame after a move (the call at the end of spin.sh, after exit 0 only);
    the read step is the same status call with a name. The service: the HTTP calls of the app. A move that the service cannot plan or confirm today (a special rune, a typed plan) is put into the session by hand, so
    that its frame after the move is still judged; the column `move` says so."""
    import rules
    import spin_one
    import status
    import turn
    import wave_change
    scan, known, reader = turn.scan, {}, service.bridge._reader()

    def once(frame, engine):   # the text of one picture is read once for both sides (the first pixel is the mark of `another`)
        key = hash(frame.reshape(-1)[3:].tobytes())
        if key not in known:
            known[key] = scan(frame, engine)
        return dict(known[key])
    turn.scan, rows = once, []
    signal = lambda text: ' '.join(w for w in text.split() if w.startswith(('wave_changed=', 'bar_changed=')))   # noqa: E731
    try:
        for battle in battles:
            folder = replay_session.resolve(battle)
            turns = [t for t in replay_session.parse_actions(folder) if t.kind == 'spin' and re.match(r'w\d', t.name) and (folder / t.ref).is_file()]
            app.start()
            with tempfile.TemporaryDirectory(prefix='bridge-waves-') as tmp:
                tools, last = Path(tmp), None
                for n, t in enumerate(turns):
                    raw, wave = (folder / t.ref).read_bytes(), re.match(r'w(\d+)', t.name)[1]
                    ref = seam.decode(raw)[1]
                    row = dict(name=f'{battle}/{t.name}', what='first wave' if last is None else 'wave change' if last != wave else 'same wave', before=turns[n - 1].live_exit if n else None)

                    def gate():
                        try:
                            with contextlib.redirect_stdout(None):
                                spin_one.capture_gate(tools, dict(defender=None, arena=False, use_ignores=False), ref)   # work order 126: the arena default, then the capture against the last judged frame
                            return 'open'
                        except turn.Stop:
                            return 'read'
                    said = lambda a: 'read' if (a.get('refused') or {}).get('code') in ('read_defender', 'wave_step', 'result_missing') else 'open'   # noqa: E731
                    answer = app.plan(another(raw, 2))
                    row.update(tools=gate(), service=said(answer), code=(answer.get('refused') or {}).get('code', 'plan'))
                    if 'read' in (row['tools'], row['service']):
                        notes = []
                        status.build(ref, reader, run_dir=tools, notes=notes, read='unlisted', arena=True)
                        read = app.read(another(raw), step='next' if row['what'] == 'wave change' else 'same')
                        row.update(tools_read=not any('READ_NOT_RECORDED' in x for x in notes), service_read='read' in read)
                        answer = app.plan(raw)
                        row.update(tools_then=gate(), service_then=said(answer))
                    last = wave
                    if t.live_exit in (0, 3) and not t.dry:
                        wave_change.mark_touch(tools)
                        live = folder / t.gate['id'] if t.gate else None
                        go = app.confirm(answer['plan'], lambda: live.read_bytes()) if 'plan' in answer and live and live.is_file() else {}
                        s, plan = service.bridge.session, answer.get('plan')
                        row['move'] = 'GO' if go.get('go') else 'by hand'
                        row['why_by_hand'] = None if go.get('go') else ((go or answer).get('refused') or dict(code='no live frame or 5 frames wanted'))['code']
                        if not go.get('go'):
                            plan, app.touch_ms = 'by-hand', 1000
                            s.plan, s.move = None, dict(id=plan, name=t.name, frame=ref, bars=rules.bars(ref, True), gate=s.folder / f'drag-gate-{n}.raw', rows=(), path=(), at=service.bridge.clock.monotonic(), seen=None, looks=0,
                                                        plan=dict(touch=dict(ms=1000), limit_ms=4850), arena=True)
                            wave_change.mark_touch(s.folder)
                        image = folder / f'{t.name}.png'
                        if t.live_exit == 0 and image.is_file():
                            after = seam.decode(image.read_bytes())[1]
                            line = status.build(after, reader, before=ref, run_dir=tools, notes=[], arena=wave_change.arena_seen(after))
                            app.result(plan, another(image.read_bytes()))
                            if s.move and s.move['seen']:
                                s.move['seen'] = (s.move['seen'][0] - 1.5, s.move['seen'][1])   # not waited: the clock of the first frame is moved
                            if s.move:
                                s.move['at'] -= 40   # an animation on the recorded frame: the service decides after 30 s
                                mine = app.result(plan, image.read_bytes())
                            row.update(tools_signal=signal(line), service_signal=signal(mine.get('signal', '')), wave=mine['wave'], screen=mine.get('screen'))
                            row['pending'] = (wave_change.unread(tools) is None, wave_change.unread(s.folder) is None)
                    row['equal'] = all(row.get(a) == row.get(b) for a, b in (('tools', 'service'), ('tools_read', 'service_read'), ('tools_then', 'service_then'), ('tools_signal', 'service_signal'))) and len(set(row.get('pending', (0, 0)))) == 1
                    rows.append(row)
                    print(' | '.join(f'{k}={v}' for k, v in row.items()), flush=True)
    finally:
        turn.scan = scan
    return rows


def waves_summary(rows):
    for what in ('first wave', 'wave change', 'same wave'):
        mine = [r for r in rows if r['what'] == what]
        print(f'{what}: {len(mine)}; (tools, service) {dict(Counter((r["tools"], r["service"]) for r in mine))}; read recorded {dict(Counter((r["tools_read"], r["service_read"]) for r in mine if "tools_read" in r))}')
    after = [r for r in rows if 'tools_signal' in r]
    print(f'frames after a move: {len(after)}; (tools, service) {dict(Counter((r["tools_signal"], r["service_signal"]) for r in after))}; next move open {dict(Counter(r["pending"] for r in after))}')
    print(f'moves: {dict(Counter(r["move"] for r in rows if "move" in r))}; equal in every column: {sum(r["equal"] for r in rows)} of {len(rows)}')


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
    p.add_argument('--speed', choices=['full', 'fast'], default='full', help='the search of --time')
    p.add_argument('--speeds', action='store_true')
    p.add_argument('--waves', action='store_true')
    p.add_argument('--sizes', action='store_true')
    p.add_argument('--results', action='store_true', help='the wave and HP bar answers on the kept frames after a move')
    p.add_argument('--runs', metavar='A,B', help='with --results: these run folders in the place of the five battles of sat-1212')
    p.add_argument('--session', type=Path, metavar='FOLDER')
    a = p.parse_args(argv)
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    replay_session.use_main_folder_data()
    if os.environ.get('TOS_REVIEW'):   # a builder worktree has no saved answers of the user
        import known_states
        known_states.REVIEW = Path(os.environ['TOS_REVIEW'])
    options = {} if a.time or a.speeds else dict(speeds=dict(full=(('--search-ms=0', f'--search-states={20000 if a.waves else a.states}'), None)))
    part = lambda todo: todo[int(a.part.split('/')[0])::int(a.part.split('/')[1])] if a.part else todo   # noqa: E731
    if a.sizes:
        found = sizes(part([c for c in cases() if not a.only or a.only in c[0]]))
        if a.json:
            a.json.write_text(json.dumps(found), encoding='utf-8')
        return 0
    with tempfile.TemporaryDirectory(prefix='bridge-replay-') as runs, Service(Path(runs), warm=not a.cold, speed=a.speed, **options) as service:
        app = service.app(pack=True)   # as the app sends its frames: time stamps, and differences
        if a.waves or a.speeds:
            rows = waves(service, app, part([b for b in BATTLES if not a.only or a.only in b])) if a.waves else speeds(app, part([c for c in cases() if c[2].kind == 'spin' and (not a.only or a.only in c[0])]))
            (waves_summary if a.waves else speeds_summary)(rows)
            if a.json:
                a.json.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding='utf-8')
            return 0
        if a.time:
            rows = times(app, a.boards, a.only)
            if a.json:
                a.json.write_text(json.dumps(rows), encoding='utf-8')
            return 0
        if a.results:
            results(app, *([tuple(a.runs.split(','))] if a.runs else []))
            return 0
        if a.session:
            own_session(app, a.session)
            return 0
        rows, todo = [], [c for c in cases() if (not a.only or a.only in c[0]) and a.kind in (None, 'spin' if c[2].kind == 'spin' else 'typed')]
        for case in part(todo):
            rows.append(one(app, *case, bridge=service.bridge))
            print(line(rows[-1]), flush=True)
        print(summary(rows))
        if a.json:
            a.json.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding='utf-8')
    return 0


if __name__ == '__main__':
    sys.exit(main())
