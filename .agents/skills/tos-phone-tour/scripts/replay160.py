"""Work order 160 (issue #144): recorded boards with the runes that the owner would set in the app, through the real spin_one.run and the fake phone. No device, no adb.

    python replay160.py --stops                              the table BEFORE: every cell that stops one of the 99 recorded planning frames of order 136, with the truth
    python replay160.py --after ROWS [--only TEXT] [--part I/N] [--seconds S]     each of these frames as the owner would play it: the PC names a rune, he sets its true colour, and so on
    python replay160.py --subset ROWS [--part I/N] [--seconds S]      played boards (`played` in the truth file): a set that repeats the reader, and a set with a wrong colour
    python replay160.py --tables ROWS [ROWS ...]             the tables from the rows (JSON lines) of --after and --subset

The truth is fixtures/wo160/truth.json: the letters and the marks of the 61 boards, typed by eye from the recorded pictures (not from a label of a reader) and checked against the typed plans of the runs.
--after: a set cell starts with "touch"; when the tools say `owner_cell_mark` for it, it gets "Don't touch"; when they say it again, the board stays closed. The end of a frame is
    path    a plan; EARLY is the gate on the planning capture (PreTouch.preflight and veto on the same picture), LIVE the whole way to the touch-down packet on the recorded capture before the touch
            (or on the planning capture again, where the recording kept none);
    stop    the text of the tool that is left.
--after and --subset read the saved answers of the owner from TOS_REVIEW, else from the main folder, and stop without them (`use_answers`). Nothing is written there.
Each row of a frame runs with the recorded options that the app can set. The wave gate of the arena is answered as the app answers it (a read of the enemy is recorded first).
Importable: `frames()`, `play(...)`, `chain(...)`.
"""
import argparse
from collections import Counter, namedtuple
import contextlib
import io
import json
import os
from pathlib import Path
import random
import re
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[3] / 'phone' / 'tools')]
TRUTH = HERE / 'fixtures' / 'wo160' / 'truth.json'
STATES = 20000
LETTERS = 'wfgldh'
Played = namedtuple('Played', 'end text path letters early live lines log')   # LINES: what actions.log says about the cells, without the time and without the lines of the set cells


def truth():
    return json.loads(TRUTH.read_text(encoding='utf-8'))


def shots():
    import replay93
    return replay93.SHOTS


def use_answers():
    """The number of states with a saved answer that count, after every gate of this process was pointed at the store: TOS_REVIEW, else the folder beside the recordings. The gates read known_states.REVIEW, the
    folder of THIS tree, and a worktree has none: then a board with brackets, a sign or a frozen rune stops for want of an answer that the owner gave long ago. Such a table says nothing, so no answer is an error."""
    import known_states
    import replay93
    import review_queue
    folder = os.environ.get('TOS_REVIEW') or replay93.REVIEW
    states = len(known_states.KnownStates(Path(folder)).by_state) if folder and (Path(folder) / 'labels.csv').is_file() else 0
    if not states:
        raise SystemExit(f'no saved answer counts in {folder}: set TOS_REVIEW to a usable copy of the review folder')
    os.environ[review_queue.SANDBOX_ENV] = '1'   # every writer of the tools refuses the real store
    known_states.REVIEW = Path(folder)
    return states


def frames():
    """The 99 frames, each with the rows and the marks of its board; [] without the recordings."""
    data, root = truth(), shots()
    if root is None:
        return []
    return [dict(frame, rows=data['boards'][frame['board']]['rows']) for frame in data['frames'] if (root / frame['file']).is_file()]


def play(pre, live, options, owner=None, states=STATES):
    """spin_one.run with the capture PRE, the capture LIVE before the touch and the set cells OWNER, on the fake phone up to the first touch-down packet. OPTIONS: the recorded ones, without `--dry` (the
    gate is asked too) and without the size of the old search."""
    options = [o for o in options if o != '--dry' and not o.startswith(('--beam=', '--max-path='))]
    import drag
    import fake_device
    import special_cells
    import spin_one
    import turn
    import wave_change
    scene = fake_device.Scene('x', pre=[str(p) for p in ([pre] if isinstance(pre, (str, Path)) else pre)], gate=str(live), post=None)
    device = fake_device.FakeDevice([scene], advance_on_drag=False, clock=fake_device.FakeClock(wall=time.time()))
    early, real, printed = [], drag.execute_plan, io.StringIO()

    def execute(adb, run, ref, plan, path, reference, **kw):
        gate = special_cells.PreTouch(ref, route=path, plan_text=plan.read_text(encoding='utf-8-sig'), shocked=kw.get('shocked', ()), shocked_series=kw.get('shocked_series', ()))
        try:
            gate.preflight()
            gate.veto(gate.reference)
            early.append('go')
        except special_cells.Refused as refusal:
            early.append(str(refusal))
        return real(adb, run, ref, plan, path, reference, **kw)
    end, text = 'path', ''
    with tempfile.TemporaryDirectory(dir=os.environ.get('TEMP')) as tmp:
        tmp = Path(tmp)
        wave_change.mark_read(tmp, 'replay')
        with device.installed(), fake_device.environment('FAKE0001'), contextlib.redirect_stdout(printed), contextlib.redirect_stderr(printed), patch.object(drag, 'execute_plan', execute):
            try:
                spin_one.run(tmp, 'x', ['--search-ms=0', f'--search-states={states}', *options], **({'owner_cells': owner} if owner else {}))
            except fake_device.RecordingEnded:   # the touch went out; the recording has nothing after it
                pass
            except (OSError, ValueError, turn.Stop, subprocess.SubprocessError) as error:
                end, text = 'stop', str(error)
        read = lambda name: (tmp / name).read_text(encoding='utf-8-sig', errors='replace') if (tmp / name).is_file() else ''   # noqa: E731
        log, actions = read('x.log'), read('actions.log')
    touched = any(d.events for d in device.drags)
    if end == 'path' and not early:   # no plan: the solver said why
        end, text = 'stop', next((line for line in log.splitlines() if re.search('ABORT=|NOT_FOUND|ERROR=|MISS|INFEASIBLE', line)), printed.getvalue().strip()[-200:])
    path = re.search(r'^\[TOS\] PATH=(.*)$', log, re.M)
    letters = {f'{x},{y}': c for (x, y), c in special_cells.plan_letters(log).items()}
    refused = re.search(r'exit=1 \| Refused before touch\. (.*?)(?: Inspect the phone|$)', actions, re.S | re.M)
    lines = [m[1] for m in re.finditer(r'\| x \| (cell .*)', actions)]
    return Played(end, text, path[1] if path and end == 'path' else None, letters, early[0] if early else None, ('go' if touched else refused[1].strip() if refused else 'refused') if early else None, lines, log)


def named_cell(text):
    """(the cells that a stop asks for) of the TEXT of the tools: the reader before the search, the cell check after it, or a mark on a set cell."""
    found = re.search(r'ABORT=unknown-or-special ([0-5],[0-4]):|unknown_or_special_cell:([0-5],[0-4])', text)
    return [found[1] or found[2]] if found else []


def chain(case, most=40):
    """CASE as the owner plays it. dict(set={cell: letter, with `!` for "Don't touch"}, steps, played, left=why it stays closed)."""
    root, owner, steps, left = shots(), {}, 0, None
    live = root / (case['live'] or case['file'])
    options = case['options'] if case['rules'] else ['--shield-rule=keep_one']
    while True:
        played = play(root / case['file'], live, options, owner)
        steps += 1
        if played.end == 'path' or steps >= most:
            break
        marked = re.match(r'owner_cell_mark:(.*?): ', played.text)
        if marked:
            cells = [tuple(map(int, c.split(','))) for c in re.findall(r'(?:^|; )([0-5],[0-4]) ', marked[1])]
            open_ = [c for c in cells if owner[c][1]]
            if not open_ or re.search(r'black-white|dragon|outline', marked[1]):
                left = 'the mark'
                break
            for c in open_:
                owner[c] = (owner[c][0], False)
            continue
        asked = [tuple(map(int, c.split(','))) for c in named_cell(played.text)]
        if not asked or set(asked) <= set(owner):
            left = 'another stop'
            break
        letter = case['rows'][asked[0][1]][asked[0][0]] if case['rows'] else '?'
        if letter == '?':
            left = 'nobody can tell the rune'
            break
        owner[asked[0]] = (letter, True)
    said = {f'{x},{y}': c + ('' if touch else '!') for (x, y), (c, touch) in owner.items()}
    return dict(set=said, steps=steps, left=left, end=played.end, text=played.text[:400], path=played.path, early=played.early, live=played.live, letters=played.letters)


def subset(case, dice):
    """A board that the tools play without a set cell: the same with three set cells that repeat the letters of the plan, and with one wrong colour. None when the board has no plan today."""
    root = shots()
    pre, live, options = root / case['file'], root / (case['live'] or case['file']), case['options']
    plain = play(pre, live, options)
    if plain.end != 'path':
        return None
    cells = [tuple(map(int, c.split(','))) for c in plain.letters]
    row = dict(name=case['name'], early=plain.early == 'go', live=plain.live[:160], lines=len(plain.lines))
    dice.shuffle(cells)
    chosen, tried = {}, 0
    for cell in cells:   # three runes without a named mark (a mark is another rule: owner_cells.MARKS)
        if len(chosen) == 3 or tried > 6:
            break
        tried += 1
        again = play(pre, live, options, {**chosen, cell: (plain.letters[f'{cell[0]},{cell[1]}'], True)})
        if not again.text.startswith('owner_cell_mark:'):
            chosen[cell] = (plain.letters[f'{cell[0]},{cell[1]}'], True)
            same = again
    if not chosen:
        return dict(row, repeat='every rune that was tried has a mark')
    other = lambda played, left_out: [line for line in played.lines if not re.match(r'cell (%s)\b' % '|'.join(f'{x},{y}' for x, y in left_out), line)]   # noqa: E731
    row.update(set={f'{x},{y}': c for (x, y), (c, _) in chosen.items()},
               repeat=dict(path=same.path == plain.path, letters=same.letters == plain.letters, early=same.early == plain.early, live=same.live == plain.live, lines=other(same, chosen) == other(plain, chosen), text=same.text[:160]))
    cell, (letter, _) = next(iter(chosen.items()))
    bad = play(pre, live, options, {cell: (dice.choice([c for c in LETTERS if c != letter]), True)})
    row['wrong'] = dict(end=bad.end, text=bad.text[:160], letter=bad.letters.get(f'{cell[0]},{cell[1]}'), differs=bad.path != plain.path or bad.letters != plain.letters, early=bad.early == plain.early, live=(bad.live == 'go') == (plain.live == 'go'),
                        lines=other(bad, [cell]) == other(plain, [cell]))
    return row


# ---- the tables -----------------------------------------------------------------------------------------------------------------------------
def table(title, head, lines):
    print(f'\n**{title}**\n\n| ' + ' | '.join(head) + ' |\n|' + '---|' * len(head))
    for line in lines:
        print('| ' + ' | '.join(str(part).replace('|', '/') for part in line) + ' |')


def counted(values):
    return ', '.join(f'{value} {n}' for value, n in Counter(values).most_common()) or '-'


def table_stops():
    """The cells of the 99 frames that stop the board, by what the reader says and what the rune is."""
    data = truth()
    groups = {}
    for frame in data['frames']:
        for cell, by, reader, letter, marks in frame['stops']:
            look = re.sub('|'.join(('Water', 'Fire', 'Wood', 'Light', 'Dark', 'Heart')), 'X', reader)
            seen = 'cannot tell' if letter == '?' else ' and '.join(m for m in marks if m not in ('enhanced', 'badge', 'dragon')) or 'no mark' + (' (enhanced or with a race badge)' if marks else '')
            right = 'no colour' if letter == '?' else 'right' if reader[:1].isupper() and dict(Water='w', Fire='f', Wood='g', Light='l', Dark='d', Heart='h').get(re.sub('[^A-Za-z].*', '', reader)) == letter else 'wrong or none'
            groups.setdefault((by, look, seen), []).append((frame['name'], frame['board'], right))
    total = sum(len(v) for v in groups.values())
    table(f'The cells that stop the {len(data["frames"])} frames ({len(data["boards"])} boards): {total}', ('stopped by', 'the reader says', 'what it is', 'cells', 'boards', 'the colour of the reader'),
          [(by, look, seen, len(v), len({x[1] for x in v}), counted(x[2] for x in v)) for (by, look, seen), v in sorted(groups.items(), key=lambda kv: (kv[0][0], -len(kv[1])))])


def marks_at(data, frame, cell):
    """The marks that I see at CELL of FRAME, without what plays as its colour (an enhanced rune, a race badge)."""
    board = [mark for mark, where in data['boards'][frame['board']]['marks'].items() if where == 'all' or cell in where]
    return [m for m in dict.fromkeys(board + [m for stop in frame['stops'] if stop[0] == cell for m in stop[4]]) if m not in ('enhanced', 'badge', 'dragon')]


def table_after(rows):
    data = truth()
    named = {f['name']: f for f in data['frames']}
    boards = {name: f['board'] for name, f in named.items()}
    kind = lambda row: ('a path, go of the early gate and on the recorded capture' if row['early'] == 'go' and row['live'] == 'go' and row['recorded'] else   # noqa: E731
                        'a path, go of the early gate and on the planning capture again (no other was kept)' if row['early'] == 'go' and row['live'] == 'go' else
                        'a path and go of the early gate; the recorded capture is refused' if row['early'] == 'go' else 'a path; the early gate refuses' if row['end'] == 'path' else f'no path: {row["left"]}')
    groups = {}
    for row in rows:
        groups.setdefault(kind(row), []).append(row)
    table(f'The {len(rows)} frames ({len({boards[r["name"]] for r in rows})} boards) with the true colours of the owner', ('end', 'frames', 'boards'), [(k, len(v), len({boards[r['name']] for r in v})) for k, v in sorted(groups.items(), key=lambda kv: -len(kv[1]))])
    lines = []
    for row in rows:
        special = {c: marks_at(data, named[row['name']], c) for c in row['set']}
        lines.append((row['name'], ' '.join(f'{c}:{v}' for c, v in row['set'].items()) or '-', '; '.join(f'{c} {" and ".join(m)}' for c, m in special.items() if m) or '-', kind(row), (row['text'] or (row['live'] if row['live'] != 'go' else '') or '')[:230]))
    table('Each frame', ('frame', 'the set', 'a mark that I see on a set rune', 'end', 'the text that is left'), lines)


def table_subset(rows):
    good = [r for r in rows if isinstance(r.get('repeat'), dict)]
    keys = ('path', 'letters', 'early', 'live', 'lines')
    table(f'{len(rows)} played boards, {len(good)} with three runes without a mark', ('set', *keys), [
        ('repeats the reader: the same as without a set', *(f'{sum(r["repeat"][k] for r in good)} of {len(good)}' for k in keys)),
        ('one wrong colour', f'another plan on {sum(r["wrong"]["differs"] for r in good)}, no plan on {sum(r["wrong"]["end"] != "path" for r in good)}', '-', *(f'the same on {sum(bool(r["wrong"][k]) for r in good)}' for k in ('early', 'live', 'lines')))])
    for r in good:
        if not all(r['repeat'][k] for k in keys) or not r['wrong']['lines']:
            print('  DIFFERS', json.dumps(r, ensure_ascii=False))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    what = p.add_mutually_exclusive_group(required=True)
    what.add_argument('--stops', action='store_true')
    what.add_argument('--after', type=Path, metavar='ROWS')
    what.add_argument('--subset', type=Path, metavar='ROWS')
    what.add_argument('--tables', type=Path, nargs='+', metavar='ROWS')
    p.add_argument('--only', default='')
    p.add_argument('--part', default='0/1')
    p.add_argument('--seconds', type=float, default=float('inf'))
    a = p.parse_args(argv)
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if a.stops:
        table_stops()
        return 0
    if a.tables:
        rows = [json.loads(line) for path in a.tables for line in path.read_text(encoding='utf-8').splitlines()]
        print('saved answers that count, by row:', counted(f'{r.get("states", 0)} states:' for r in rows))
        after = [r for r in rows if 'steps' in r]
        if after:
            table_after(after)
        if len(after) < len(rows):
            table_subset([r for r in rows if 'steps' not in r])
        return 0
    states = use_answers()
    out = a.after or a.subset
    if a.subset:
        cases = truth()['played']
    else:
        cases = frames()
    part, parts = map(int, a.part.split('/'))
    done = {json.loads(line)['name'] for line in out.read_text(encoding='utf-8').splitlines()} if out.is_file() else set()
    todo = [c for c in cases[part::parts] if c['name'] not in done and a.only in c['name']]
    end = time.monotonic() + a.seconds
    for n, case in enumerate(todo):
        if time.monotonic() > end:
            print(f'STOPPED by --seconds: {len(todo) - n} left')
            return 124
        row = subset(case, random.Random(case['name'])) if a.subset else dict(chain(case), recorded=bool(case['live']))
        row = dict(name=case['name'], states=states, **{k: v for k, v in (row or {'skipped': 'no plan without a set cell'}).items() if k != 'name'})
        with out.open('a', encoding='utf-8') as f:
            f.write(json.dumps(row, ensure_ascii=False) + '\n')
        print(json.dumps(row, ensure_ascii=False)[:300], flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
