"""Work order 130 (issue #82): how often does auto-wave stop on the recorded battles, for which reason, and does it still stop where it must? Over HTTP, as the app plays. No phone, no adb.

    python bridge/auto_stops.py [--part I/N] [--only TEXT] [--truth same,ended,changed] [--tree DIR] [--json FILE]     play the recorded moves of golden/auto-moves.json
    python bridge/auto_stops.py --table FILE [FILE ...]                                                               the tables of the runs that --json kept
    python bridge/auto_stops.py --pictures [--part I/N] [--tree DIR] [--json FILE]                                    the wave answer alone, on EVERY recorded capture after a move (no HTTP, no search)

Each recorded move is one auto-wave session: the step of the user (the read in the arena, the icon elsewhere), `plan` on the recorded planning frame, `confirm` with the recorded capture before the
touch, `result` with the first recorded capture of the settled screen (two captures 1.5 s apart by the clock), then the next `plan` by the ID of that frame and its `confirm`. The four places are judged
each by itself: a move that the service cannot plan or confirm (a special rune, a stop) is put into the session by hand, so that the frame after it is still judged. When an answer asks for another
capture (`again`, `need`), the next recorded capture of the SAME still screen is sent (after 9 s and more, where the app has one after 0.4 s): the table shows what another capture gives, not how
long it takes. --tree DIR takes the bridge/ folder of another tree (the table "before").
"""
import argparse
from collections import Counter
from hashlib import sha256
import inspect
import json
import os
from pathlib import Path
import pickle
import re
import shutil
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
for _i, _a in enumerate(sys.argv):   # the modules of the other tree, before anything of this one is imported
    if _a == '--tree' and _i + 1 < len(sys.argv):
        sys.path.insert(0, str(Path(sys.argv[_i + 1]).resolve()))
        break
else:
    sys.path.insert(0, str(HERE))
import seam  # noqa: E402  (the import path of the tools)
import drag  # noqa: E402
import replay_client  # noqa: E402
import replay_session  # noqa: E402
import rules  # noqa: E402
import wave_change  # noqa: E402

FILE = HERE / 'golden' / 'auto-moves.json'
MOST = 12          # captures that one place may ask for (the bounds of the service are smaller: this one only ends a fault)
# The kind of a stop, from its code and its text: (kind, pattern). The first one that fits counts.
KINDS = (
    ('the bar was not readable before the move', r'(?:cannot be read|not readable) before'),
    ('the bar is not readable', r'(?:cannot be read|not readable)(?: after| \(|:|$| on )|enemy_bar_unreadable|bar_hidden'),
    ('full before and after the move', r'was full before and after'),
    ('the counter "stepped"', r'counter stepped'),
    ('the picture moved', r'picture changed'),
    ('a bar at another place, or one bar less', r'at other places|has no bar before it|new bar place|one enemy HP bar less|fewer bars|more bars|second bar is above'),
    ('a bar ended', r'HP bar is ended|HP bar ended'),
    ('a bar rose', r'HP bar rose|lower bar fell'),
    ('the wave changed', r'wave is changed|wave changed|wave yes|another line-up|another enemy picture'),
    ('the board did not change', r'board did not change'),
    ('the text of the screen', r'team HP|last hit|battle screen|battle is over|banner'),
    ('the icon of the enemy', r'enemy_rule|enemy icon'),
    ('a kind of board without a live proof', r'first_live_kind'),
    ('the read of a defender (arena)', r'read_defender'),
)


def moves():
    """[(session, move)] of golden/auto-moves.json, the move as a dict; `before` holds the captures of the settled screen after the move before when that screen is the one of this planning frame."""
    out = []
    for session, rows in json.loads(FILE.read_text(encoding='utf-8'))['moves'].items():
        last = None
        for name, ref, gate, after, next_ref, next_gate, truth in rows:
            path = {'p': f'drag-gate-{gate}.post.raw', 's': f'{name}.png', 'a': f'{name}-after.png'}
            move = dict(name=name, ref=ref, gate=f'drag-gate-{gate}.raw', after=[path[c] for c in after], next_ref=next_ref, next_gate=f'drag-gate-{next_gate}.raw' if next_gate else None, truth=truth,
                        before=last['after'] if last and last['next_ref'] == ref else [])
            out.append((session, move))
            last = move
    return out


def options_of(folder):
    """{move name: (fields of the session, flags)} of the recorded spin.sh moves. A flag that names cells is a rule of one board: auto-wave does not take it."""
    out = {}
    for t in replay_session.parse_actions(folder):
        if t.kind == 'spin':
            fields, _ = replay_client.fields_of(t)
            fields['flags'] = {k: v for k, v in fields['flags'].items() if k not in rules.ONE_BOARD}
            out[t.name] = fields
    return out


class Captures:
    """The recorded captures as the app would send them. A service from before work order 176 (--tree) takes no picture twice, so a capture that is used again gets another first pixel (a corner of the HUD that no reader uses)."""

    def __init__(self, folder):
        self.folder, self.used, self.kept = folder, Counter(), {}

    def __call__(self, name):
        if name not in self.kept:
            data = (self.folder / name).read_bytes()
            self.kept[name] = data if len(data) == drag.RAW_BYTES else seam.decode(data)[0] if seam.decode(data)[2] == 'png540' else data   # a planning frame that was kept as PNG has the pixels of the recorder
        self.used[name] += 1
        return self.kept[name] if self.used[name] == 1 else replay_client.another(self.kept[name], self.used[name] - 1)

    def frame(self, name):
        self(name)
        self.used[name] -= 1
        return seam.decode(self.kept[name])[1]


class _Time:
    """`time` for the modules of a tree from before work order 130, whose service has no clock of its own: CLOCK for the rules, the real time for the stopwatches and the file names. So both tables have a
    clock that stands still, and no busy machine makes a frame too old."""

    def __init__(self, clock):
        self.monotonic, self.sleep, self.perf_counter_ns = clock.monotonic, clock.sleep, clock.stamp

    def __getattr__(self, name):
        return getattr(time, name)


def service_on(clock, runs, speeds):
    """A service whose rules and whose app ask CLOCK, whatever its tree is."""
    import core
    import server
    own = 'clock' in inspect.signature(core.Bridge.__init__).parameters
    if not own:
        for module in (core, server, seam, drag, replay_client):
            module.time = _Time(clock)
    service = replay_client.Service(runs, speeds=speeds, **(dict(clock=clock) if own else {}))
    service.bridge.clock = clock
    return service


def reason(answer):
    """Why an answer stops auto-wave: `code: text`, or None."""
    refused = answer.get('refused')
    if refused:
        return f'{refused["code"]}: {refused["text"]}'
    auto = answer.get('auto') or {}
    return None if auto.get('may_continue') else str(auto.get('reason'))


def asks(answer):
    """True when the service wants another capture of a still screen in the place of a stop (work order 130: `again` with a number of tries; the board that still moves has none)."""
    return bool((answer.get('again') or {}).get('of') or (answer.get('need') or {}).get('code'))


def bars_of(frame, arena):
    """The enemy HP bars as the service reads them (before work order 130: the reading of the tools, in the arena and elsewhere)."""
    return rules.bars(frame, arena) if len(inspect.signature(rules.bars).parameters) > 1 else rules.bars(frame)


def by_hand(service, frame, arena):
    """A move that the service did not confirm, as if it had been sent: the frame after it is judged all the same."""
    s = service.bridge.session
    s.plan, s.stop, s.need_step = None, None, None
    s.move = dict(id='by-hand', name='by-hand', frame=frame, bars=bars_of(frame, arena), gate=s.folder / 'drag-gate-0.raw', rows=(), path=(), at=service.bridge.clock.monotonic(), seen=None, seen_stamp=None,
                  plan=dict(call={}, first_live=[], touch=dict(ms=1000), limit_ms=4850), arena=arena, looks=0, unread=None, reading=None, gone=False, dark=None, prior=None)   # the keys of a real move (core.Bridge._gate): test_battle_over.py compares them
    if arena:
        wave_change.mark_touch(s.folder)
    return 'by-hand'


def confirm(service, app, plan, captures, names):
    """(the last answer, how many captures were sent) of the confirm with the captures NAMES, one after the other while the service asks for another one."""
    answer = None
    for n, name in enumerate(names[:MOST]):
        answer = app.confirm(plan, lambda: captures(name))   # noqa: B023  (called at once)
        if answer.get('go') or not asks(answer):
            return answer, n + 1
    return answer, len(names[:MOST])


def same_board(captures, names, ref):
    """The captures NAMES that show the board of REF pixel for pixel: the live frame of a confirm must."""
    board = drag.board(captures.frame(ref))
    return [n for n in names if (drag.board(captures.frame(n)) == board).all()]


def play(service, app, session, move, fields):
    """One recorded move; the row of the table."""
    import defender
    folder = replay_session.resolve(session)
    captures, row = Captures(folder), dict(session=session, move=move['name'], next_ref=move['next_ref'], truth=move['truth'])
    ref = captures.frame(move['ref'])
    arena = row['arena'] = bool(wave_change.arena_seen(ref))
    label = defender.read(ref).label
    name = fields.pop('defender', None) or 'unlisted'
    try:
        app.start(mode='auto-wave', **fields)
    except ValueError as error:   # a team whose profile is not complete, a flag that the app cannot set: the default rules
        row['fields'] = str(error)[:120]
        app.start(mode='auto-wave')
    if arena:
        opened = app.read(captures(move['ref']), name, icon_read=label)
    else:
        opened = app.post('session/wave', dict(step='same', icon_read=label))
    row['opened'] = reason(opened)

    # the planning frame of the first turn, and the capture before the touch (for the moves of one wave: at a real change only the frame after the move is the question)
    go, answer = {}, {}
    if move['truth'] == 'same':
        still = [move['ref'], *same_board(captures, [move['gate'], *reversed(move['before'])], move['ref'])]
        answer = app.plan(captures(move['ref']))
        row['plan'] = []
        while 'need' in answer and len(row['plan']) < 3:
            row['plan'].append('need: ' + answer['need'].get('code', 'marks'))
            count = answer['need']['frames']
            answer = app.plan(*[captures(still[(1 + n) % len(still)]) for n in range(count)])
        row['plan'].append(reason(answer) or 'plan')
    if 'plan' in answer:
        go, row['confirms'] = confirm(service, app, answer['plan'], captures, [n for n in still if n != move['ref']] or [move['gate']])
        row['confirm'] = 'go' if go.get('go') else reason(go)
    plan = answer['plan'] if go.get('go') else by_hand(service, captures.frame(move['gate']), arena)
    if not go.get('go'):
        app.touch_ms = 1040

    # the screen after the move: each recorded capture twice, 1.5 s apart (that settles a still screen), until the service has judged. When it wants another look at a still screen: the later captures
    # that show the same board, then the same capture again (a recording has no other one)
    after = [*move['after'], move['next_ref'], *([move['next_gate']] if move['next_gate'] else [])]
    said, sent, asked, shown = {}, 0, [], None
    for shown in after:
        for _ in range(2):
            said, sent = app.result(plan, captures(shown)), sent + 1
            if said.get('again_ms') is None or asks(said):
                break
            service.bridge.clock.forward(max(1.5, said['again_ms'] / 1000))
        others = same_board(captures, after[after.index(shown) + 1:], shown) if asks(said) else []
        while asks(said) and sent < MOST:
            asked.append(said['again']['code'])
            service.bridge.clock.forward(said['again_ms'] / 1000)
            shown = others.pop(0) if others else shown
            said, sent = app.result(plan, captures(shown)), sent + 1
        if said.get('again_ms') is None:
            break
    else:   # no capture settles (a counter of combos, a dimmed board on every one): the service decides after 30 s
        service.bridge.clock.forward(40)
        said, sent = app.result(plan, captures(shown)), sent + 1
    row.update(judged=shown, results=sent, asked=asked, settled=said.get('settled'), wave=said.get('wave'), sub_wave=said.get('sub_wave'), signal=said.get('signal'),
               hp=[','.join(b['text'] for b in bars_of(captures.frame(move['gate']), arena)) or None, said.get('enemy_hp')], why=said.get('why'), result=reason(said), screen=said.get('screen'))

    # the next turn, when auto-wave goes on: on the frame that was judged, or (it has not the pixels of the recorder) on the next recorded planning frame
    if row['result'] is None:
        s = service.bridge.session
        named = next(iter(s.kept.values()))[0][0].label == 'recorder'
        answer = app.plan(frame=said['frame_ids'][-1]) if named else app.plan(captures(move['next_ref']))
        planned = shown if named else move['next_ref']
        while 'need' in answer and len(row.get('next_needs', ())) < 2:
            row['next_needs'] = [*row.get('next_needs', ()), answer['need'].get('code', 'marks')]
            answer, planned = app.plan(*[captures(move['next_ref']) for _ in range(answer['need']['frames'])]), move['next_ref']
        row['next_plan'] = reason(answer) or 'plan'
        if 'plan' in answer:
            live = same_board(captures, [n for n in (move['next_ref'], move['next_gate']) if n and n != planned], planned)
            if live:
                go, row['next_confirms'] = confirm(service, app, answer['plan'], captures, live)
                row['next_confirm'] = 'go' if go.get('go') else reason(go)
    return row


def kind(text, why=()):
    """The kind of a stop for the tables. WHY: the two answers about the enemy (`why` of a result): the HP bars say more than the first reason, because each of the two alone stops auto-wave."""
    if text is None or text in ('plan', 'go'):
        return None
    if text.startswith(('the wave is ', 'the enemy HP bar is ')):
        text = ' | '.join([*(why or ()), text])
    for name, pattern in KINDS:
        if re.search(pattern, text):
            return name
    return text.partition(':')[0][:60]


def table(rows):
    """The tables: the stops of each place by kind, for the moves of one wave, and what happens at the real changes."""
    out = []
    same = [r for r in rows if r['truth'] == 'same']
    if same:
        out.append(f'moves after which the wave and every HP bar was still there: {len(same)} (arena {sum(r["arena"] for r in same)}, stage {sum(not r["arena"] for r in same)}), in {len({r["session"] for r in same})} run folders')
        for title, get in (('plan (the first planning frame of auto-wave)', lambda r: r['plan'][-1]), ('confirm (the capture before the touch)', lambda r: r.get('confirm')), ('result', lambda r: r['result']),
                           ('the next plan', lambda r: r.get('next_plan')), ('the next confirm', lambda r: r.get('next_confirm'))):
            mine = [r for r in same if title == 'result' or get(r) is not None]
            what = lambda r: kind(get(r), r.get('why') if title == 'result' else ())   # noqa: B023, E731
            kinds = Counter(map(what, mine))
            stops = len(mine) - kinds.pop(None, 0)
            out.append(f'{title}: {len(mine)} moves, stop {stops} ({100 * stops / max(1, len(mine)):.0f} percent)')
            out += [f'    {n:4d}  {k}   e.g. ' + ', '.join([f'{r["session"]}/{r["move"]}' for r in mine if what(r) == k][:4]) for k, n in kinds.most_common()]
        asked = Counter(code for r in same for code in [*r.get('asked', ()), *[n for n in r.get('plan', ()) if n.startswith('need')], *r.get('next_needs', ())])
        looked = [r for r in same if (r.get('confirms') or 1) > 1 or r.get('asked')]
        out.append(f'another capture was asked for: {dict(asked)}; moves with more than one live frame: {sum((r.get("confirms") or 1) > 1 for r in same)}, GO after it {sum((r.get("confirms") or 1) > 1 and r["confirm"] == "go" for r in same)}; '
                   f'result asked again: {sum(bool(r.get("asked")) for r in looked)}, auto goes on after it {sum(bool(r.get("asked")) and r["result"] is None for r in looked)}')
    for truth in ('changed', 'ended'):
        mine = [r for r in rows if r['truth'] == truth]
        if mine:
            out.append(f'truth `{truth}`: {len(mine)} moves; `result` says {dict(Counter((r["wave"], r["sub_wave"]) for r in mine))}; auto-wave goes on: {[r["session"] + "/" + r["move"] for r in mine if r["result"] is None]}')
    return '\n'.join(out)


def pictures(todo):
    """The wave answer of the service for the capture before the touch against EVERY later capture of the move, each by itself: a real change or an ended bar must never read `same` on any of them."""
    import core
    rows, judge = [], getattr(getattr(core, 'wave_look', None), 'judge_frames', wave_change.judge_frames)   # before work order 130 the service had the answer of the tools
    for session, move in todo:
        captures = Captures(replay_session.resolve(session))
        before = captures.frame(move['gate'])
        arena = bool(wave_change.arena_seen(before))
        for name in [*move['after'], move['next_ref'], *([move['next_gate']] if move['next_gate'] else [])]:
            verdict = judge(before, captures.frame(name), arena=arena)
            rows.append(dict(session=session, move=move['name'], truth=move['truth'], arena=arena, capture=name, wave=verdict.changed, sub_wave=verdict.sub_wave, code=verdict.code, own=getattr(verdict, 'own', ''),
                             reason=verdict.reason[:160]))
    return rows


def pictures_table(rows):
    out = []
    for truth in ('same', 'ended', 'changed'):
        mine = [r for r in rows if r['truth'] == truth]
        goes = [r for r in mine if r['wave'] == 'no' and r['sub_wave'] == 'same']
        out.append(f'truth `{truth}`: {len(mine)} captures of {len({(r["session"], r["move"]) for r in mine})} moves; the same wave and the same bars: {len(goes)}' + (f' {[(r["session"], r["move"], r["capture"]) for r in goes]}' if truth != 'same' else '')
                   + f'; by rule {dict(Counter((r["code"], r["wave"], r["sub_wave"]) for r in mine).most_common())}')
    return '\n'.join(out)


def remember(file):
    """turn.scan (the text reader: seconds for a frame) with a memory of its answers by the pixels of the frame, without the first one (the mark of `another`). FILE keeps it between two runs. Returns
    the function that writes the file."""
    import turn
    known, real = pickle.loads(file.read_bytes()) if file.is_file() else {}, turn.scan

    def scan(frame, reader):
        key = sha256(frame.reshape(-1)[3:].tobytes()).hexdigest()
        if key not in known:
            known[key] = real(frame, reader)
        return dict(known[key])
    turn.scan = scan
    return lambda: file.write_bytes(pickle.dumps(known))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    p.add_argument('--part', default='0/1', metavar='I/N')
    p.add_argument('--only', default='', metavar='TEXT', help='only the moves with this text in FOLDER/NAME')
    p.add_argument('--truth', default='same,ended,changed')
    p.add_argument('--tree', metavar='DIR', help='the bridge/ folder of another tree')
    p.add_argument('--json', type=Path)
    p.add_argument('--scans', type=Path, metavar='FILE', help='keep the text readings of the frames for the next run')
    p.add_argument('--table', type=Path, nargs='+', metavar='FILE')
    p.add_argument('--pictures', action='store_true')
    a = p.parse_args(argv)
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if a.table:
        rows = [row for file in a.table for row in json.loads(file.read_text(encoding='utf-8'))]
        print(pictures_table(rows) if rows and 'capture' in rows[0] else table(rows))
        return 0
    replay_session.use_main_folder_data()
    if os.environ.get('TOS_REVIEW'):   # a builder worktree has no saved answers of the user
        import known_states
        known_states.REVIEW = Path(os.environ['TOS_REVIEW'])
    part, parts = map(int, a.part.split('/'))
    todo = [(s, m) for s, m in moves() if a.only in f'{s}/{m["name"]}' and m['truth'] in a.truth.split(',')][part::parts]
    if a.pictures:
        rows = pictures(todo)
        print(pictures_table(rows))
    else:
        import clock as clocks   # (a tree from before work order 130 has none: the one beside this file)
        rows, options = [], {}
        few = dict(full=(('--search-ms=0', '--search-states=20000'), ('--search-ms=0', '--search-states=400000')))   # this table is about the enemy, not about the path: a small search first
        save = remember(a.scans) if a.scans else lambda: None
        with tempfile.TemporaryDirectory(prefix='bridge-auto-') as runs, service_on(clocks.Hand(), Path(runs), few) as service:
            app = service.app()
            for session, move in todo:
                if session not in options:
                    options[session] = options_of(replay_session.resolve(session))
                rows.append(play(service, app, session, move, dict(options[session].get(move['name'], {}))))
                print(' | '.join(f'{k}={v}' for k, v in rows[-1].items() if v not in (None, [])), flush=True)
                shutil.rmtree(service.bridge.session.folder, ignore_errors=True)   # a frame has 1.9 MB
                service.bridge.session.folder.mkdir()
                save()
        print(table(rows))
    if a.json:
        a.json.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding='utf-8')
    return 0


if __name__ == '__main__':
    sys.exit(main())
