"""Work order 147: where the time between the picture and the GO goes, and how many bytes go over the line. Recorded files only (read only). No phone, no adb.

    python bridge/wire_table.py --before LOGCAT RUN [--since HH:MM:SS] [--until HH:MM:SS]   each plan and confirm of a run folder of the bridge, joined with the log of the app (a logcat file)
    python bridge/wire_table.py --sends [--part I/N] [--own FOLDER ...] [--both N] [--json FILE]
                                                each recorded send through the real service (HTTP) as the app of order 147 sends it; each N-th one also as the app before it (whole frames): the answers must be equal
    python bridge/wire_table.py --sizes [--part I/N] [--json FILE]     the same frames of each recorded send without the service: only the bytes, each frame rebuilt by frames.unpack (fast: all recorded sends)
    python bridge/wire_table.py --lines FILE [FILE ...]     the bytes of each call, and the time of its upload at 20, 5 and 1 Mbit/s, from the JSON files of --sends and --sizes
    python bridge/wire_table.py --lost [--part I/N] [--own FOLDER ...] [--only-own] [--json FILE]
                                                round 2: each recorded send with a Go that gets NO answer, through the real service: the bytes of the next plan with the rule of round 1 and with the rule of today
    python bridge/wire_table.py --lost-sizes [--part I/N] [--json FILE]     the same two frames of each recorded send without the service: only the bytes
    python bridge/wire_table.py --lost-session RUN [--deaf ROW ...] [--rule NAME ...]     a recorded session of the app in which calls got no answer (a run folder of the bridge), played again through the real service with the
                                                rule of round 1, the rule of today, and a rule that names the newest frame first: the bytes of each plan, and how often a base that was not sure was wrong

`Phone` is the rule of the app (android/.../net/Packing.kt) in Python, line for line: a frame of the recorder goes packed, and as the difference to the newest frame that the service surely has; when no
such frame is left, to a frame of a request that got no answer.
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
    """The app of work order 147 (the rule of round 2). `held`: number of the ID -> whole bytes of the frames that the service SURELY has (an answer without a refusal named them). `maybe`: the same for the
    frames of a request that left the phone and got no answer: the service has them or not, and the number is the ID that they have when it read them. `newest`: the last ID of the service, or a larger
    number; `exact`: it IS the last ID. A base counts while fewer than BASES IDs came after it. A sure frame is named first; a frame of `maybe` only when no sure one is left.
    `calls`: (call, bytes of the body, [the base ('f3' sure, 'f3?' not sure), or 'alone', or 'whole']) of each request.

    For the replays and the tests, `fate` says what happens to the next request with a name: `{'confirm': 'never'}` (it leaves the phone and never comes to the service), `'late'` (the service does it, and no
    answer comes to the phone), `'held'` (it comes to the service only at `deliver()`, behind later requests). The app sees the same thing each time: no answer."""
    WHOLE, BASES, ALONE_LIKELY, BROKEN = frame_heads.SIZES['recorder'], 4, 800_000, ('base_gone', 'bad_frame')
    FIRST = 'sure'   # 'sent': the newest frame is named, sure or not. NOT the rule of the app: only for the table of --lost

    def __init__(self, *args, **options):
        super().__init__(*args, **dict(options, stamps=True, pack=False))
        self.held, self.maybe, self.newest, self.exact = {}, {}, 0, False
        self.calls, self.ways, self.fate, self.waiting = [], [], {}, []

    def forget(self):
        self.held, self.maybe, self.newest, self.exact = {}, {}, 0, False

    def started(self):
        """The answer to `session/start` came: this session of the service has given no ID yet."""
        self.forget()
        self.exact = True

    def start(self, **fields):
        self.forget()
        super().start(**fields)
        self.started()

    def _base(self):
        """(number, whole bytes, sure) of the frame that the next difference names, or None."""
        sure = max((n for n in self.held if self.newest - n < self.BASES), default=None)
        guess = max((n for n in self.maybe if self.newest - n < self.BASES), default=None)
        if guess is not None and (sure is None or (self.FIRST == 'sent' and guess > sure)):
            return guess, self.maybe[guess], False
        return None if sure is None else (sure, self.held[sure], True)

    def _entry(self, frame):
        plain = dict(stamp=getattr(frame, 'stamp', None) or self.clock.stamp(), format={self.WHOLE: 'recorder', 16 + 1080 * 2340 * 4: 'screencap'}.get(len(frame), 'png'))
        if len(frame) != self.WHOLE:
            self.ways.append('whole')
            return dict(plain, bytes=len(frame)), frame
        named = self._base()
        difference = frame_heads.pack(frame, named[1]) if named else None
        alone = frame_heads.pack(frame) if difference is None or len(difference) > self.ALONE_LIKELY else None
        data, base = (difference, named) if difference is not None and (alone is None or len(difference) <= len(alone)) else (alone, None)
        if len(data) >= len(frame):
            self.ways.append('whole')
            return dict(plain, bytes=len(frame)), frame
        self.ways.append(f'f{base[0]}{"" if base[2] else "?"}' if base else 'alone')   # the base, for the tables
        return dict(plain, bytes=len(data), packed=True, sha256=sha256(frame).hexdigest(), **({'base': f'f{base[0]}'} if base else {})), data

    def send(self, name, body, datas=(), frames=()):
        self.ways = self.ways[-len(frames):] if frames else []
        fate = self.fate.pop(name, None)
        try:
            if fate in ('never', 'held'):
                self.wire, answer = len(json.dumps(body).encode()) + 1 + sum(len(d) for d in datas), None
                if fate == 'held':
                    self.waiting.append((name, body, datas, frames))
            else:
                answer = super().send(name, body, datas, frames)
        except Exception:
            self.forget()   # an answer came, and it is not usable (another status): nobody knows what the service has
            raise
        finally:
            self.calls.append((name, self.wire, list(self.ways)))
        if fate:
            self.lost(frames)
            return dict(lost=fate, service=answer)
        self.answered(frames, answer.get('frame_ids'), (answer.get('refused') or {}).get('code'))
        return answer

    def deliver(self):
        """The requests that were held back come to the service now. Their answers come to nobody; they are returned for the tables."""
        waiting, self.waiting = self.waiting, []
        return [replay_client.App.send(self, *request) for request in waiting]

    def lost(self, frames):
        """A request with FRAMES left the phone and no answer came. The service read each frame, or some, or none: the sure frames stay (each frame of the request counts as one ID, which can only end a
        base early), and the frames of the request are bases that are NOT sure. Only when the app knew the last ID: only then the IDs that it counts are the IDs that the service gave."""
        if not frames:
            return
        if self.exact:
            self.maybe.update((self.newest + n, bytes(f)) for n, f in enumerate(frames, 1) if len(f) == self.WHOLE)
        self.newest, self.exact = self.newest + len(frames), False
        self._trim()

    def answered(self, frames, ids, refused):
        found = [re.fullmatch(r'f([1-9][0-9]{0,8})', name, re.A) if isinstance(name, str) else None for name in ids or ()]
        numbers = [int(m[1]) for m in found if m]
        if len(numbers) != len(found) or len(numbers) > len(frames) or any(b != a + 1 for a, b in zip(numbers, numbers[1:])):
            return self.forget()
        if refused in self.BROKEN:
            self.held, self.maybe = {}, {}
        if numbers:
            self.newest, self.exact = numbers[-1], True
            self.maybe = {n: f for n, f in self.maybe.items() if n < numbers[0]}   # the service gave these IDs to the frames of THIS request
        elif frames:
            self.newest, self.exact = self.newest + len(frames), False
        if refused is None and len(numbers) == len(frames):
            self.held.update((n, bytes(f)) for n, f in zip(numbers, frames) if len(f) == self.WHOLE)
        self._trim()

    def _trim(self):
        self.held = {n: f for n, f in self.held.items() if self.newest - n < self.BASES and n <= self.newest}
        sure = max(self.held, default=0)
        self.maybe = {n: f for n, f in self.maybe.items() if self.newest - n < self.BASES and sure < n <= self.newest}   # a frame that is not sure is never named while a newer sure one is there


class Round1(Phone):
    """The rule of the first round of work order 147 (head `a0ac2a1`): after a request without an answer nothing is a base. For the column "before" of --lost."""

    def lost(self, frames):
        self.forget()


class SentFirst(Phone):
    """NOT the rule of the app: the newest frame is named, also when it is a frame of a request without an answer. For the count of wrong guesses in --lost."""
    FIRST = 'sent'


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


# ---- round 2: a call without an answer ----------------------------------------------------------------------------------------------------------

FATES = ('never', 'too_old', 'go', 'held')   # of a confirm that gets no answer: it never comes to the service; it comes too late; it comes in time and gets a GO; it comes behind the `not_sent` of the app
GIVES_UP = 3.6                               # s: the app waits 3.5 s for the answer to a confirm (net/Bridge.kt, Limits)


def code(answer):
    return None if answer is None else (answer.get('refused') or {}).get('code') or ('go' if answer.get('go') else 'plan' if 'plan' in answer else 'ok')


def lost_go(app, folder, t, fate):
    """One recorded send with a Go that gets no answer, as the app plays it: plan, ticket, the confirm (FATE), `not_sent`, then the next plan on a new capture. The capture of the confirm is the recorded
    live frame with one other pixel; the capture of the next plan is the recorded live frame itself: a real later capture of the same board. Returns (what the two plans say, the calls, what the service
    said to the confirm) or None (options that the app cannot set, a frame of another size, no plan)."""
    fields, left = replay_client.fields_of(t)
    raw, live = (folder / t.ref).read_bytes(), (folder / t.gate['id']).read_bytes()
    if left or len(raw) != Phone.WHOLE or len(live) != Phone.WHOLE:
        return None
    app.start(**fields)
    if replay_client.arena(raw):
        app.read(replay_client.another(raw), fields.get('defender', 'unlisted'))
    app.calls = []
    first = app.plan(raw)
    if not first.get('plan'):
        return None
    app.fate = dict(confirm='late' if fate in ('too_old', 'go') else fate)

    def capture():
        if fate == 'too_old':
            app.clock.forward(GIVES_UP)
        return replay_client.another(live)
    gone = app.confirm(first['plan'], capture)
    app.result(first['plan'], None, touch='not_sent')   # Turns.notSent: the service must hear that nothing was played
    if fate != 'too_old':
        app.clock.forward(GIVES_UP)
    late = app.deliver()
    return [kept(first), kept(app.plan(live))], [(name, size, ways) for name, size, ways in app.calls if name != 'ticket'], code(gone['service'] or (late[0] if late else None))


def lost(todo, own):
    """Each recorded send with a lost Go, with the rule of round 1 and with the rule of today, through the real service. The fate of the confirm changes from send to send (FATES)."""
    few = dict(full=(('--search-ms=0', '--search-states=20000'), None))
    rows = []
    with tempfile.TemporaryDirectory(prefix='wire-table-') as runs:
        clock = clocks.Hand()
        with replay_client.Service(Path(runs), speeds=few, clock=clock) as service:
            before, after = (rule(service.server.server_port, service.token, clock=clock) for rule in (Round1, Phone))
            for n, (name, folder, t) in enumerate(todo):
                fate = FATES[n % len(FATES)]
                old, new = lost_go(before, folder, t, fate), lost_go(after, folder, t, fate)
                if old is None or new is None:
                    continue
                row = dict(name=name, own=folder in own, fate=fate, service=new[2], before=old[1], calls=new[1], equal=old[0] == new[0], said=['refused' if 'refused' in a else 'plan' for a in new[0]])
                rows.append(row)
                print(f'{name:<34} confirm {fate:<8} (the service: {new[2]}) | next plan, round 1: {old[1][-1][1] / 1000:.0f} KB ({",".join(old[1][-1][2])}) | now: {new[1][-1][1] / 1000:.0f} KB ({",".join(new[1][-1][2])}) | '
                      f'the two plans say the same: {row["equal"]} ({", ".join(row["said"])})', flush=True)
    return rows


def lost_sizes(todo):
    """The next plan after a lost Go without the service: the recorded live frame packed alone (round 1) and as the difference to the planning frame (today), rebuilt with frames.unpack."""
    rows = []
    for name, folder, t in todo:
        raw, live = (folder / t.ref).read_bytes(), (folder / t.gate['id']).read_bytes()
        if raw.startswith(b'\x89PNG'):
            raw = seam.decode(raw)[0]
        if len(raw) != Phone.WHOLE or len(live) != Phone.WHOLE:
            continue
        calls = {}
        for rule in (Round1, Phone):
            app = rule(1, 'no request')
            app.exact = True
            app.answered([raw], ['f1'], None)                     # the plan
            app.lost([replay_client.another(live)])               # the confirm without an answer
            entry, data = app._entry(live)                        # the next plan
            base = app.held.get(int(entry['base'][1:])) if 'base' in entry else None
            assert frame_heads.unpack(frame_heads.Sent(data, entry['stamp'], 'recorder', True, entry.get('base'), entry['sha256']), base) == live, name
            calls[rule] = [('plan', len(data), [app.ways[-1]])]
        rows.append(dict(name=name, own=False, before=calls[Round1], calls=calls[Phone]))
    return rows


def lost_lines(files):
    rows = [row for file in files for row in json.loads(Path(file).read_text(encoding='utf-8'))]
    print('| Sends | Of the app itself | The confirm without an answer | Next plan with the rule of round 1: KB median (90 %, largest), way | Now: KB median (90 %, largest), way | '
          + ' | '.join(f'upload of the median at {speed} Mbit/s: round 1 -> now, s' for speed in LINES) + ' | The two plans say the same with both rules |')
    print('|---|---|---|---|---|' + '---|' * len(LINES) + '---|')
    for own in (True, False):
        for fate in (*FATES, None):
            part = [r for r in rows if r['own'] == own and (fate is None or r.get('fate') == fate)]
            if not part or (fate is None and len({r.get('fate') for r in part}) < 2 and 'fate' in part[0]):
                continue
            def column(key):   # noqa: E306
                m, p, top = middle([r[key][-1][1] for r in part])
                ways = {}
                for r in part:
                    way = r[key][-1][2][0]
                    way = way if way in ('alone', 'whole') else 'difference to a sure frame' if not way.endswith('?') else 'difference to a frame that is not sure'
                    ways[way] = ways.get(way, 0) + 1
                return m, f'{m / 1000:.0f} ({p / 1000:.0f}, {top / 1000:.0f}), ' + ', '.join(f'{k} {v}' for k, v in ways.items())
            (old, old_text), (new, new_text) = column('before'), column('calls')
            fates = {}
            for r in part:
                key = '{}: the service says {}'.format(r['fate'], r['service']) if 'fate' in r else 'not played (bytes only)'
                fates[key] = fates.get(key, 0) + 1
            equal = [r['equal'] for r in part if 'equal' in r]
            same = '{} of {}'.format(sum(equal), len(equal)) if equal else 'not played'
            print(f'| {len(part)} | {"yes" if own else "no"} | ' + '; '.join(f'{k} ({v})' for k, v in sorted(fates.items())) + f' | {old_text} | {new_text} | '
                  + ' | '.join(f'{old * 8 / speed / 1e6:.2f} -> {new * 8 / speed / 1e6:.2f}' for speed in LINES) + f' | {same} |')
    return rows


def lost_session(run, deaf=(), rules=()):
    """A recorded session of the app (the journal `bridge.jsonl` of RUN and its frames) in which calls got no answer, played again through the real service in the order in which the requests CAME to the
    service, one time for each rule. Which calls had no answer at the app:
    - a confirm with a refusal in the journal and a `not_sent` of the app for its plan (the app says `not_sent` only when it heard no refusal: `Turns.permit`), or a `not_sent` after a ticket with no confirm
      in the journal at all: that confirm never came to the service as a whole request;
    - the rows of DEAF (numbers of journal rows, from 0): for a plan that the app gave up.
    A frame that the service did not keep is replaced by the planning frame of its plan with one other pixel. A plan that is refused for its base (`base_gone`, `bad_frame`) is asked again with a new capture:
    the same frame with one other pixel. Only sessions without a played move. RULES: only these (Round1, Phone, SentFirst): a long session takes about 30 s for each rule and 5 plans."""
    run = Path(run)
    rows = [json.loads(line) for line in (run / 'bridge.jsonl').read_text(encoding='utf-8').splitlines()]
    files = {sha256(f.read_bytes()).hexdigest()[:16]: f for f in sorted(run.glob('*.raw'))}
    at = lambda row: sum(float(x) * k for x, k in zip(row['time'][11:26].split(':'), (3600, 60, 1)))   # noqa: E731
    few = dict(full=(('--search-ms=0', '--search-states=20000'), None))
    found = {}
    for rule in [r for r in (Round1, Phone, SentFirst) if not rules or r.__name__ in rules]:
        with tempfile.TemporaryDirectory(prefix='wire-table-') as runs:
            clock = clocks.Hand()
            with replay_client.Service(Path(runs), speeds=few, clock=clock) as service:
                app = rule(service.server.server_port, service.token, clock=clock)
                plans, shots, skip, out, now = {}, {}, set(), [], at(rows[0])

                def note(i, heard, said, text=''):
                    name, size, ways = app.calls[-1]
                    out.append(dict(row=i, call=name, bytes=size, ways=ways, heard=heard, service=said, text=text))

                for i, row in enumerate(rows):
                    call, request, frames = row['call'], row['request'], row['frames']
                    if i in skip:
                        continue
                    clock.forward(max(0.0, at(row) - now))
                    now = max(now, at(row))
                    if call == 'session/start':
                        app.start(**{k: v for k, v in request.items() if k != 'speed'})   # the search is not the matter: a fixed number of states
                    elif call == 'session/stop':
                        break
                    elif call == 'session/wave' and not frames:
                        app.post(call, request)
                    elif call == 'plan' and len(frames) == 1 and 'frame' not in request:
                        shot = files[frames[0]['sha256']].read_bytes()
                        for mark in (0, 4):   # 4: a new capture after a refusal for the base
                            if i in deaf and not mark:
                                app.fate = dict(plan='late')
                            answer = app.plan(replay_client.another(shot, mark) if mark else shot)
                            said = answer.get('service', answer)
                            note(i, None if 'lost' in answer else code(answer), code(said), 'a new capture after the refusal' if mark else '')
                            if code(said) not in Phone.BROKEN:
                                break
                        plans[row['answer'].get('plan')], shots[row['answer'].get('plan')] = said.get('plan'), shot
                    elif call == 'ticket':
                        old = request['plan']
                        confirm = next((j for j in range(i + 1, len(rows)) if rows[j]['call'] == 'confirm' and rows[j]['request']['plan'] == old), None)
                        told = next((j for j in range(i + 1, len(rows)) if rows[j]['call'] == 'result' and rows[j]['request'] == dict(plan=old, touch='not_sent')), None)
                        if confirm is None and told is None:   # the app asked for a ticket and sent no picture
                            app.post('ticket', dict(plan=plans[old]))
                            continue
                        heard = confirm is not None and (rows[confirm]['answer'].get('go') or told is None)
                        fate = None if heard else 'never' if confirm is None else 'held' if told < confirm else 'late'
                        kept_file = files.get(rows[confirm]['frames'][0]['sha256']) if confirm is not None else None

                        def capture():
                            nonlocal now
                            if fate in (None, 'late'):
                                clock.forward(max(0.0, at(rows[confirm]) - now))   # noqa: B023
                                now = max(now, at(rows[confirm]))   # noqa: B023
                            return kept_file.read_bytes() if kept_file else replay_client.another(shots[old], 2)   # noqa: B023
                        if fate:
                            app.fate = dict(confirm=fate)
                        ago = rows[confirm]['request']['captured_ms_ago'] if confirm is not None else 300
                        answer = app.confirm(plans[old], capture, captured_ms_ago=ago)
                        note(i, None if 'lost' in answer else code(answer), code(answer.get('service', answer)), {None: '', 'never': 'it never came to the service', 'held': 'it comes behind `not_sent`', 'late': ''}[fate]
                             + ('' if kept_file else '; the frame was not kept: the planning frame with one other pixel'))
                        if fate != 'held' and confirm is not None:
                            skip.add(confirm)
                    elif call == 'confirm':   # held: it comes now
                        said, = app.deliver()
                        next(e for e in reversed(out) if e['call'] == 'confirm')['service'] = code(said)
                    elif call == 'result' and request.get('touch') == 'not_sent':
                        app.result(plans[request['plan']], None, touch='not_sent')
                    else:
                        raise SystemExit(f'row {i} ({call}): this replay does only sessions without a played move and without a named frame')
                found[rule.__name__] = out
    names = dict(Round1='round 1 (nothing is a base after a call without an answer)', Phone='today (a sure frame first)', SentFirst='NOT built (the newest frame first, sure or not)')
    print('| Journal row | Call | The app heard | The service said | ' + ' | '.join(f'{names[k]}: KB, way' for k in found) + ' |')
    print('|---|---|---|---|' + '---|' * len(found))
    table = {k: {} for k in found}
    for k, out in found.items():
        seen = {}
        for e in out:
            seen[e['row']] = seen.get(e['row'], 0) + 1
            table[k][(e['row'], seen[e['row']])] = e
    for key in sorted({key for t in table.values() for key in t}):
        cells = [table[k].get(key) for k in found]
        one = next(c for c in cells if c)
        heard = ' / '.join(dict.fromkeys('no answer' if c['heard'] is None else c['heard'] for c in cells if c))
        said = ' / '.join(dict.fromkeys(str(c['service']) for c in cells if c))
        again, text = ' (again)' if key[1] > 1 else '', ': ' + one['text'].strip('; ') if one['text'] else ''
        print(f'| {key[0]}{again} | {one["call"]}{text} | {heard} | {said} | ' + ' | '.join('-' if c is None else '{:.0f}, {}'.format(c['bytes'] / 1000, ','.join(c['ways'])) for c in cells) + ' |')
    for k, out in found.items():
        silent = [n for n, e in enumerate(out) if e['heard'] is None]
        after = [next((x for x in out[n + 1:] if x['call'] == 'plan'), None) for n in silent]
        after = list({id(x): x for x in after if x}.values())
        guesses = [e for e in out if any(w.endswith('?') for w in e['ways'])]
        wrong = [e for e in guesses if e['service'] in Phone.BROKEN]
        sizes = ', '.join('{:.0f} KB'.format(e['bytes'] / 1000) for e in after) or 'none'
        total = sum(e['bytes'] for e in out) / 1000
        print(f'{names[k]}: calls without an answer {len(silent)}; the next plan after each: {sizes}; requests that name a frame that is not sure: {len(guesses)}, of them refused for the base: {len(wrong)}; '
              f'all plan and confirm requests: {len(out)}, {total:.0f} KB')
    return found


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
    p.add_argument('--lost', action='store_true')
    p.add_argument('--lost-sizes', action='store_true')
    p.add_argument('--lost-lines', nargs='+', metavar='FILE', help='the table of the JSON files of --lost and --lost-sizes')
    p.add_argument('--lost-session', type=Path, metavar='RUN')
    p.add_argument('--rule', nargs='*', default=[], choices=['Round1', 'Phone', 'SentFirst'], help='with --lost-session: only these rules')
    p.add_argument('--deaf', nargs='*', type=int, default=[], metavar='ROW', help='with --lost-session: journal rows (from 0) whose answer did not come to the app')
    a = p.parse_args(argv)
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if a.lost_lines:
        lost_lines(a.lost_lines)
        return 0
    if a.lost_session or a.lost or a.lost_sizes:
        import os
        replay_session.use_main_folder_data()
        if os.environ.get('TOS_REVIEW'):
            import known_states
            known_states.REVIEW = Path(os.environ['TOS_REVIEW'])
        if a.lost_session:
            lost_session(a.lost_session, a.deaf, a.rule)
            return 0
        own = [folder.resolve() for folder in a.own]
        todo = [c for c in (replay_client.cases() if a.lost_sizes else cases(own)) if not a.only_own or c[1] in own]
        if a.part:
            todo = todo[int(a.part.split('/')[0])::int(a.part.split('/')[1])]
        rows = lost_sizes(todo) if a.lost_sizes else lost(todo, own)
        if a.json:
            a.json.write_text(json.dumps(rows), encoding='utf-8')
            lost_lines([a.json])
        return 0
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
    p.error('one of --before, --sends, --sizes, --lines, --lost, --lost-sizes, --lost-lines, --lost-session')
    return 2


if __name__ == '__main__':
    sys.exit(main())
