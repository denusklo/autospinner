"""Work order 139 (issue #89): what happened in one session of the service, as one table. It reads the two text files of the run folder (`bridge.jsonl`, `actions.log`) and, when a line needs a name, the
pictures beside them. It writes nothing, asks no clock and needs the standard library only, so it can run while the service still plays.

    python bridge/session_report.py SESSION-FOLDER          phone/screenshots/bridge/DATE-TIME-ID

One line for each event, in the order of time:

  start, wave step, end   what the user set; each wave step with its `icon_read` (`-`: the step named none)
  plan                    the path that the service offered
  refused                 the call, the code and the text of a refusal, and if the service asks for another picture for this `confirm`
  again                   the service asks for another picture: `looks again` after a move, `plan looks again` before a plan
  note                    `a reading that decides nothing`, with the two pictures that the service compared:
                            after a move       the LIVE picture that got the GO (drag-gate-NUMBER.raw), and the picture after the move (drag-gate-NUMBER.post.raw)
                            before the touch   the planning picture (tNNN.ref.raw), and the live picture
                            before a plan      the last picture that was judged, and the new planning picture
  GO                      the permission for one touch: `age_ms`, and which confirm of its plan it was
  result                  the judgement of a move: the touch, DOWN to UP against the event list, the wave and the HP bars
  auto stop               why auto-wave stopped: the code, then the whole reason. A `confirm` that asks for another picture has its own count, and it is a stop only when the app did not send that picture
  failed                  a request that was not valid, or a fault of the service (bridge.jsonl has no line for it)

Under the table: the counts that the checklists of work orders 130 and 132 ask for. What both files say is counted in both, and a difference is said. `?` = the files do not say it. NOT SAVED = the service
judged this picture, and no file of the folder has it. A line that cannot be read is counted and shown, also a last line that is cut.

Exit codes: 0 the table was printed; 2 no table, the reason is on stderr (no such folder, no session folder, no line of the right form).
"""
import argparse
from bisect import bisect_left
import calendar
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import accumulate
import json
from pathlib import Path
import re
import sys

# A time as the service writes it (datetime.isoformat with a zone). No call of `datetime` here: test_clock.py lists each one in bridge/, and this file asks no clock.
WHEN = re.compile(r'(\d{4})-([01]\d)-([0-3]\d)T([0-2]\d):([0-5]\d):([0-5]\d)(?:\.(\d{6}))?([+-])([01]\d):([0-5]\d)', re.A)
OBJECTS = ('refused', 'auto', 'again', 'need', 'touch', 'search', 'first_batch')   # of an answer: an object or nothing
# The words of core.py that this report looks for in actions.log. test_session_report.py reads core.py: a word that is not there any more fails there, not in the session.
SPIN, NOTE, LOOK, PLAN_LOOK, GO_LINE, FAILED = 'guarded spin ', 'a reading that decides nothing: ', 'looks again (', 'plan looks again: ', 'GO given to the app', ' failed: '
CUT = 'the line is cut (no line feed at its end)'
SHOWN = 200   # characters of a line that cannot be read


class NoSession(ValueError):
    """The folder, or a file in it, is not what the report needs."""


def moment(text):
    """The microseconds of a time, on one scale for every zone. ValueError for a text of another form."""
    m = WHEN.fullmatch(text)
    if not m:
        raise ValueError('no time of the service')
    away = (int(m[9]) * 60 + int(m[10])) * (60 if m[8] == '+' else -60)
    return (calendar.timegm(tuple(map(int, m.groups()[:6]))) - away) * 10 ** 6 + int(m[7] or 0)


def lines_of(path):
    """[(line number, text, whole)] without the empty lines. Only the line feed ends a line: a text can hold other characters that `splitlines` takes for an end. WHOLE: False for a last line without a line
    feed. The service writes each line with one, so this line is cut, also when what is left of it looks like a good line."""
    lines = path.read_text(encoding='utf-8', errors='replace').split('\n')
    return [(n, text, n < len(lines)) for n, text in enumerate(lines, 1) if text.strip()]


def failed(name, text):
    """True for the log line of a request that has no line in the journal: it was not valid, or the service had a fault."""
    return name == 'bridge' and bool(re.match(r'\S+' + re.escape(FAILED), text))


class Row:
    """One request: a line of bridge.jsonl, and the lines of actions.log that were written while it ran. NUMBER: of the line in the journal. GAP: the line before it cannot be read, so lines of the log that
    stand here can belong to that request."""

    def __init__(self, line, number=0, gap=False):
        try:
            data = json.loads(line)
        except (ValueError, RecursionError) as error:
            raise ValueError('no JSON') from error
        if not isinstance(data, dict):
            raise ValueError('no JSON object')
        for key, kind in (('time', str), ('call', str), ('request', dict), ('frames', list), ('answer', dict)):
            if not isinstance(data.get(key), kind):
                raise ValueError(f'`{key}` is not there, or it has another form')
        self.call, self.request, self.frames, self.answer = data['call'], data['request'], data['frames'], data['answer']
        if (any(not isinstance(self.answer.get(key) or {}, dict) for key in OBJECTS) or any(not isinstance(f, dict) for f in self.frames)
                or not isinstance(self.answer.get('frame_ids') or [], list) or not isinstance(self.request.get('wave_step') or {}, dict)):
            raise ValueError('a part of the request or of the answer has another form')
        self.at, self.clock, self.number, self.gap = moment(data['time']), data['time'][11:19], number, gap
        self.lines = []    # [(time, clock, name, text)] of actions.log
        self.before = []   # the same, of requests before this one that have no line in the journal
        self.name = '-'    # tNNN: the plan that this request is about; `?` = a plan that no line of the journal gave

    def part(self, key):
        return self.answer.get(key) or {}

    @property
    def refused(self):
        return self.part('refused').get('code')

    @property
    def judged(self):
        """True for the `result` that closed a move: not refused, and no wish for another picture."""
        return self.call == 'result' and not self.part('refused') and self.answer.get('again_ms') is None

    def tag(self, n):
        """The ID that the service gave picture N of this request (f1, f2, ...). It gives none to a picture that it refused before it looked at it."""
        ids = self.answer.get('frame_ids') or []
        return ids[n] if n < len(ids) else 'f?'


class Session:
    def __init__(self, folder):
        self.folder = folder = Path(folder)
        journal, log = folder / 'bridge.jsonl', folder / 'actions.log'
        if not folder.is_dir():
            raise NoSession(f'{folder}: there is no such folder')
        if not journal.is_file():
            inside = sorted(p.parent.name for p in folder.glob('*/bridge.jsonl'))
            raise NoSession(f'{folder}: no bridge.jsonl in it. ' + (f'It holds {len(inside)} session folders, the newest is {inside[-1]}: name one of them' if inside else 'This is no session folder of the service'))
        if not log.is_file():
            raise NoSession(f'{log}: there is no such file')
        self.rows, self.log, self.unread, self._files = [], [], [], None
        self.open_end = False   # True: the last line of the journal cannot be read, so nobody knows what the last request was
        for number, text, whole in lines_of(journal):
            try:
                if not whole:
                    raise ValueError(CUT)
                self.rows.append(Row(text, number, self.open_end))
                self.open_end = False
            except ValueError as error:
                self.unread.append((journal.name, number, str(error), text))
                self.open_end = True
        if not self.rows:
            raise NoSession(f'{journal}: no line of it is a request of the service')
        for number, text, whole in lines_of(log):
            parts = text.split(' | ', 2)
            try:
                if not whole:
                    raise ValueError(CUT)
                if len(parts) != 3:
                    raise ValueError('not `TIME | NAME | TEXT`')
                self.log.append((moment(parts[0]), parts[0][11:19], parts[1], parts[2]))
            except ValueError as error:
                self.unread.append((log.name, number, str(error), text))
        if not self.log:
            raise NoSession(f'{log}: no line of it has the form `TIME | NAME | TEXT`')
        # The service answers one request at a time, and it writes the line of the journal last. So a line of the log belongs to the first request whose time is not before it.
        ends, self.rest = list(accumulate((row.at for row in self.rows), max)), []
        for line in self.log:
            n = bisect_left(ends, line[0])
            (self.rows[n].lines if n < len(ends) else self.rest).append(line)
        for row in self.rows:
            own = max((n + 1 for n, (_, _, name, text) in enumerate(row.lines) if failed(name, text)), default=0)
            row.before, row.lines = row.lines[:own], row.lines[own:]
        self._name_the_plans()

    def _name_the_plans(self):
        """The journal names a plan by its ID, the log and the files by tNNN: the last search of a `plan` request is the one that its answer is about (`fast` can search two times)."""
        ids = {}
        for row in self.rows:
            if row.call == 'plan':
                names = [name for _, _, name, text in row.lines if re.fullmatch(r't\d{3,}', name, re.A) and text.startswith(SPIN) and not text.startswith(SPIN + 'exit ')]
                row.name = names[-1] if names else '-'
                if isinstance(row.answer.get('plan'), str):
                    ids[row.answer['plan']] = row.name
            elif 'plan' in row.request:
                row.name = ids.get(row.request['plan'], '?') if isinstance(row.request['plan'], str) else '?'

    # ---- the pictures --------------------------------------------------------------------------------------------------------------
    def picture(self, row, n):
        """The file that has picture N of a request (by the hash in the journal), with the ID of the picture; or the words that no file has it."""
        if self._files is None:   # read one time, and only when a line needs a name: 2 MB for each picture
            self._files = defaultdict(list)
            for path in sorted(self.folder.iterdir()):
                if path.suffix in ('.raw', '.png') and path.is_file():
                    self._files[sha256(path.read_bytes()).hexdigest()[:16]].append(path.name)
        entry = row.frames[n]
        names = self._files.get(entry.get('sha256'), ())
        if names:
            return f'{" = ".join(names)} ({row.tag(n)})'
        if not entry.get('sha256') or entry.get('format') not in (None, 'recorder'):   # the folder keeps another form of these bytes
            return f'{row.tag(n)}: file ?'
        return f'{row.tag(n)}: NOT SAVED'

    def captures(self):
        """[[[(request, n), ...], ...]]: for each picture that came (by its hash) its captures, and for each capture the places where it came. A newer time stamp is another capture: the picture of a screen on which
        nothing moves is the same each time (work order 176)."""
        came = defaultdict(list)
        for row in self.rows:
            for n, entry in enumerate(row.frames):
                if entry.get('sha256'):
                    captures, stamp = came[entry['sha256']], entry.get('stamp')
                    last = captures[-1][-1] if captures else None
                    before = last[0].frames[last[1]].get('stamp') if last else None
                    if last and not (type(stamp) is type(before) is int and stamp > before):
                        captures[-1].append((row, n))
                    else:
                        captures.append([(row, n)])
        return list(came.values())

    def repeated(self):
        """[[(request, n), ...]]: ONE capture that came more than one time (the same hash and no newer time stamp). The service refuses each later one, so no pair of saved files can show this."""
        return [places for captures in self.captures() for places in captures if len(places) > 1]

    def _planning(self, row):
        name = f'{row.name}.ref.raw'
        return '?' if row.name in ('-', '?') else name if (self.folder / name).is_file() else f'{name}: NOT SAVED'

    def _live(self, row):
        """The live picture of the move that this `result` is about (core.Session.move): the one of the `confirm` that got the GO for its plan. The service compares the picture after a move with THIS one, not
        with the planning picture."""
        for earlier in reversed(self.rows[:self.rows.index(row)]):
            if earlier.call == 'confirm' and earlier.answer.get('go') is True and earlier.frames and earlier.request.get('plan') == row.request.get('plan'):
                return self.picture(earlier, 0)
        return '?'

    def _last_judged(self, row):
        """The picture that auto-wave compares the next planning picture with (core.Session.last): the one of the last judged move or of the last read step. A wave step takes it away."""
        lost = max((number for name, number, *_ in self.unread if name == 'bridge.jsonl' and number < row.number), default=0)
        for earlier in reversed(self.rows[:self.rows.index(row)]):
            if earlier.call == 'session/start' or earlier.number < lost:   # a file with two sessions; a line that cannot be read can be a later judgement
                break
            if earlier.call == 'session/wave' and earlier.part('refused'):   # a read that did not count changes nothing
                continue
            if earlier.call == 'session/wave' or earlier.request.get('wave_step'):
                return self.picture(earlier, 0) if earlier.answer.get('read') and earlier.frames else '?'
            if earlier.judged and earlier.frames:
                return self.picture(earlier, 0)
        return '?'

    def compared(self, row, n=None):
        """The two pictures that the service compared (core.py: _judge, _gate, _before_plan). The first one is the live picture of the move for a `result`, the planning picture for a `confirm`, and the last
        judged picture for a `plan`. N: which picture of the request the note is about, None when the files do not say it."""
        first = {'result': self._live, 'confirm': self._planning, 'plan': self._last_judged}.get(row.call, lambda _: '?')(row)
        if n is None and len(row.frames) != 1:
            return first, 'one of ' + ', '.join(self.picture(row, k) for k in range(len(row.frames))) if row.frames else '?'
        return first, self.picture(row, n or 0)

    # ---- the events ----------------------------------------------------------------------------------------------------------------
    @staticmethod
    def _step(step, answer):
        """The words of a wave step (a call of its own, or a part of `plan`)."""
        said = [str(step.get('step', '?'))] + [f'{key} {json.dumps(step[key], ensure_ascii=False) if isinstance(step[key], dict) else step[key]}' for key in ('mode', 'flags', 'defender') if step.get(key)]
        return ', '.join(said + [f'icon_read {step.get("icon_read") or "-"}'] + ([f'now wave {answer["wave"]}'] if 'wave' in answer else []))

    def _event(self, row, tries, lists):
        """(word, text) of one request, or None: a ticket, and the wait for a board that still moves."""
        a, q = row.answer, row.request
        again = row.part('again')
        turn = f' ({again["try"]} of {again["of"]})' if 'try' in again and 'of' in again else ''
        if row.part('refused'):
            return 'refused', f'{row.call} {row.refused or "?"}: {row.part("refused").get("text", "?")}' + (f' | asks for another picture{turn}: {again.get("code", "?")}' if again else '')
        if row.call == 'session/start':
            given = [f'{key} {json.dumps(q[key], ensure_ascii=False)}' for key in ('team', 'stage', 'flags', 'arena', 'defender', 'use_team_ignores', 'hp_floor') if q.get(key)]
            return 'start', ', '.join([f'mode {a.get("mode", "?")}', f'speed {a.get("speed", "?")}', *given])
        if row.call == 'session/wave':
            return 'wave step', self._step(q, a)
        if row.call == 'session/stop':
            return 'end', 'the app ended the session'
        if row.call == 'ticket':
            return None
        if row.call == 'plan' and a.get('plan'):
            ran, kind = str(row.part('search').get('ran', '')), a.get('first_live_kind')
            return 'plan', (f'{a.get("combos", "?")} combos, first batch {row.part("first_batch").get("combos", "?")}, {a.get("moves", "?")} moves, enemy HP {a.get("enemy_hp") or "?"}, icon {a.get("enemy_icon") or "?"}'
                            + (f', search {ran}' if ' ' in ran else '') + (f', first_live_kind {kind}' if kind else ''))
        if row.call == 'plan' and a.get('need'):
            need = row.part('need')
            return ('again', f'plan looks again: {need["code"]}: {need.get("why", "?")}') if need.get('code') else ('need', f'{need.get("frames", "?")} pictures of the same board: {need.get("why", "?")}')
        if row.call == 'confirm' and a.get('go') is True:
            return 'GO', f'age_ms {a.get("age_ms", "?")}, confirm {tries[row.request.get("plan")]} of this plan, the list has {lists.get(q.get("plan"), "?")} ms'
        if row.call == 'result':
            why = '; '.join(map(str, a.get('why') or ['?']))
            if not row.judged:
                return None if again.get('code', 'board_moves') == 'board_moves' else ('again', f'looks again{turn}: {again["code"]}: {why}')
            took = f', DOWN to UP {q["down_to_up_ms"]} ms (the list has {lists.get(q.get("plan"), "?")} ms)' if 'down_to_up_ms' in q else ''
            clear = q.get('touch') == 'not_sent' or (a.get('wave'), a.get('sub_wave')) == ('same', 'same')
            return 'result', (f'touch {q.get("touch", "?")}{took}, board changed {({True: "yes", False: "no"}).get(a.get("board_changed"), "?")}, enemy HP {a.get("enemy_hp") or "?"}; {why}'
                              + ('' if clear else f' | pictures: {" and ".join(self.compared(row))}'))
        return '?', f'{row.call}: a request or an answer that this report does not know'

    @staticmethod
    def stop_of(row):
        """(code, reason) when the answer says that auto-wave has stopped, else None. Two answers say `may_continue: false` and are no stop: after a GO the move is open (no reason), and the wait for the next
        picture of a move has the code of its wish."""
        auto = row.part('auto')
        if auto.get('may_continue') is not False or auto.get('reason') is None:
            return None
        if row.call == 'result' and row.answer.get('again_ms') is not None and auto.get('code') == row.part('again').get('code'):
            return None
        return auto.get('code') or '?', str(auto['reason'])

    def _another_came(self, at):
        """True when request AT is a refused `confirm` that asks for one more live picture, and the app sent it: the next request but a ticket is a `confirm` of the same plan. The stop in the answer is over
        then, and nobody tapped (PROTOCOL.md: only the next live frame of the same plan can open auto-wave again; an app that does not send it stops)."""
        row, after = self.rows[at], next((later for later in self.rows[at + 1:] if later.call != 'ticket'), None)
        return bool(row.call == 'confirm' and row.part('again') and after and after.call == 'confirm' and after.request.get('plan') == row.request.get('plan'))

    def events(self):
        """[(clock, plan, word, text)]."""
        out, open_stop, tries, lists = [], None, Counter(), {}
        for at, row in enumerate(self.rows):
            for _, clock, name, text in row.before:
                out += self._line_event(clock, name, text)
            notes, n = sum(text.startswith(NOTE) for *_, text in row.lines), 0
            for _, clock, name, text in row.lines:   # the service looks at the pictures of a request in their order: as many notes as pictures = one for each
                out += self._line_event(clock, name, text, None if row.gap else row, n if notes == len(row.frames) else None)
                n += text.startswith(NOTE)
            if row.call == 'confirm' and isinstance(row.request.get('plan'), str):
                tries[row.request['plan']] += 1
            if row.call == 'plan' and isinstance(row.answer.get('plan'), str):
                lists[row.answer['plan']] = row.part('touch').get('ms', '?')
            step = row.request.get('wave_step')
            if step:
                out.append((row.clock, '-', 'wave step', self._step(step, {})))
            elif row.call == 'session/wave' and row.part('refused'):   # what the user said is shown also when the step was refused
                out.append((row.clock, '-', 'wave step', self._step(row.request, {})))
            event = self._event(row, tries, lists)
            if event:
                out.append((row.clock, row.name, *event))
            stop = None if self._another_came(at) else self.stop_of(row)
            if stop and stop != open_stop:   # each later answer repeats an open stop
                out.append((row.clock, row.name, 'auto stop', f'{stop[0]}: {stop[1]}'))
            open_stop = stop
        for _, clock, name, text in self.rest:   # of a request that has no line yet, or never got one
            out += self._line_event(clock, name, text)
            if text == 'session stop' and self.rows[-1].call != 'session/stop':   # the service writes it again when the next session begins
                out.append((clock, '-', 'end', '?: the last line of bridge.jsonl cannot be read' if self.open_end else 'a new session began'))
        return out

    def _line_event(self, clock, name, text, row=None, n=None):
        """The events that only the log has. ROW: the request of the line, None when the journal has no line for it. N: see `compared`."""
        if failed(name, text):
            return [(clock, '-', 'failed', text)]
        if not text.startswith(NOTE):
            return []
        said = re.match(re.escape(NOTE) + r'`([a-z_]+)`: .*?the rule says: (.*)', text)
        one, two = self.compared(row, n) if row else ('?', '?')
        return [(clock, row.name if row else '-', 'note', f'{said[1] if said else "?"}: {one} AND {two} | {said[2] if said else text}')]

    # ---- the counts ----------------------------------------------------------------------------------------------------------------
    def counts(self, events):
        """[(label, text)]."""
        def both(mine, pattern):
            there = sum(bool(re.match(pattern, text)) for _, _, _, text in self.log)
            return str(mine) if mine == there else f'{mine} in bridge.jsonl, {there} in actions.log: THE TWO FILES DO NOT AGREE'

        def names(values):
            return f' ({", ".join(f"{k} {n}" for k, n in sorted(Counter(values).items()))})' if values else ''

        def kinds(word):
            found = [text.partition(':')[0] for _, _, w, text in events if w == word]
            return str(len(found)) + names(found)
        confirms = [row for row in self.rows if row.call == 'confirm']
        gos = [row for row in confirms if row.answer.get('go') is True]
        tried = defaultdict(list)   # plan -> its confirms in their order: GO, or the code of the refusal. A second one is a second tap on Go, or a request that the phone sent again
        for row in confirms:
            tried[str(row.request.get('plan'))].append('GO' if row.answer.get('go') is True else str(row.refused or '?'))
        more = [f'{row.name}: {", ".join(found)}' for row in gos if len(found := tried[str(row.request.get('plan'))]) > 1]
        tickets = Counter(row.request['ticket'] for row in confirms if isinstance(row.request.get('ticket'), str))
        closed = {str(row.request.get('plan')) for row in self.rows if row.judged}
        lost = [row.name for row in gos if str(row.request.get('plan')) not in closed]
        steps = [row.request.get('wave_step') or (row.request if row.call == 'session/wave' else {}) for row in self.rows]
        reads = [str(step['icon_read']) for step in steps if step.get('icon_read')]
        twice = [' = '.join(f'{row.tag(n)} {row.clock}' for row, n in places) for places in self.repeated()]
        still = sum(len(captures) - 1 for captures in self.captures())
        refused = [str(row.refused or '?') for row in self.rows if row.part('refused')]
        looks = [row.part('again').get('code') for row in self.rows if row.call == 'result' and not row.part('refused') and row.part('again').get('code') not in (None, 'board_moves')]
        plan_looks = [row.part('need')['code'] for row in self.rows if row.call == 'plan' and row.part('need').get('code')]
        asks = [str(row.part('again').get('code', '?')) for row in confirms if row.part('refused') and row.part('again')]
        return [
            ('GO', both(len(gos), re.escape(GO_LINE)) + (f'; one confirm for each GO: {"no (" + "; ".join(more) + ")" if more else "yes"}' if gos else '')),
            ('age_ms of each GO', ', '.join(f'{row.name} {row.answer.get("age_ms", "?")}' for row in gos) or '-'),
            ('GO without a judged result', f'{len(lost)}' + (f' ({", ".join(lost)})' if lost else '')),
            ('the same confirm two times', str(sum(n - 1 for n in tickets.values()))),
            ('connections of the phone', '? (no line of the two files names a connection)'),
            ('capture_too_old', both(refused.count('capture_too_old'), r'\S+ refused capture_too_old: ')),
            ('looks again', both(len(looks), re.escape(LOOK)) + names(looks)),
            ('plan looks again', both(len(plan_looks), re.escape(PLAN_LOOK)) + names(plan_looks)),
            ('a reading that decides nothing', kinds('note')),
            ('icon_read', str(len(reads)) + names(reads)),
            ('enemy_rule', both(refused.count('enemy_rule'), r'\S+ refused enemy_rule: ')),
            ('auto stop', kinds('auto stop')),
            ('asks for another picture', str(len(asks)) + names(asks)),
            ('refused', str(len(refused)) + names(refused)),
            ('failed', str(sum(word == 'failed' for _, _, word, _ in events))),
            ('pictures that came', f'{sum(len(row.frames) for row in self.rows)}, ' + (f'{len(twice)} MORE THAN ONE TIME: {"; ".join(twice)}' if twice else 'no picture two times')
             + (f'; {still} equal to an earlier one, with a newer time stamp: a screen on which nothing moved' if still else '')),
            ('lines that cannot be read', str(len(self.unread)))]

    def text(self):
        calls = Counter(row.call for row in self.rows)
        events = self.events()
        out = [f'SESSION {self.folder.resolve().name} | {self.rows[0].clock} to {self.rows[-1].clock} | {len(self.rows)} requests: ' + ', '.join(f'{call} {n}' for call, n in calls.items()), '',
               f'{"time":<9} {"plan":<5} {"event":<10} what']
        if calls['session/start'] > 1:   # the service cannot write such a file, a person can
            out.insert(1, f'NOTE bridge.jsonl holds {calls["session/start"]} sessions: each count is a sum, and a name (t001, f1, a file) can belong to another one of them')
        out += [f'{clock:<9} {name:<5} {word:<10} {text}' for clock, name, word, text in events]
        out += ['', 'COUNTS'] + [f'{label:<31} {text}' for label, text in self.counts(events)]
        out += [f'  {name} line {number}: {why}: {text[:SHOWN]}{" ..." if len(text) > SHOWN else ""}' for name, number, why, text in self.unread]
        return '\n'.join(out)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    p.add_argument('folder', metavar='SESSION-FOLDER', type=Path)
    a = p.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8', errors='replace')
    try:
        text = Session(a.folder).text()   # the whole table first: a fault never leaves half of one
    except (NoSession, OSError) as error:
        print(f'session_report: {error}', file=sys.stderr)
        return 2
    except Exception as error:   # a fault of this report is no table
        print(f'session_report: fault: {type(error).__name__}: {error}', file=sys.stderr)
        return 2
    print(text)
    return 0


if __name__ == '__main__':
    sys.exit(main())
