"""Work order 154 (OP-1 of the options design, issue #119): the ONE table of the options. Every option of spin.sh (rules.FLAGS, SESSION, ALWAYS, NOT_HERE) and every field of a session start has
its class here, and a class A entry has what the app shows: its title, its choices, its short text for the bar, its group and the pairs that cannot go together. The app keeps no such table:
`GET /v1/options` gives this one (PROTOCOL.md, "The options"), and `session/rules` takes only what it offers.

  A   the app shows it as a choice (version 1)
  B   later. No list offers it; the calls of before work order 154 (`session/start`, `session/wave`, `plan`) take it as before
  C   never a choice of the app

A rule of a wave has a group: `enemy` (it is the word of the user about ONE enemy in ONE phase: after a sign that the enemy may be another one it is to check) or `path` (it is about the path
only). A flag that this table does not offer counts as `enemy`.

    python bridge/options.py --recorded [--json FILE]                              the recorded spin.sh commands by class: how many the choices of the app cover
    python bridge/options.py --left-out [--part I/N] [--only TEXT] [--states N] [--scans FILE] [--json FILE]
                                                                                   the recorded commands with --move-time-ms, --beam, --max-path, --start, --end or --arena whose planning
                                                                                   frame exists: the plan of the service with these options and without them
    python bridge/options.py --left-out-table FILE [FILE ...]                      the table of the runs that --left-out --json kept
"""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import rules  # noqa: E402  (FLAGS and check_flags: the patterns and the rules of spin.sh; it sets the import path of the tools)
import team_profile  # noqa: E402

A, B, C = 'A', 'B', 'C'
COLOURS = (('w', 'Water'), ('f', 'Fire'), ('g', 'Wood'), ('l', 'Light'), ('d', 'Dark'), ('h', 'Heart'))
FIVE = ('w', 'f', 'g', 'l', 'd')              # the five colours of a five-colour shield: Heart is no colour of it
LINE, PLAIN, JOIN = 40, 'plain', ' \u00b7 '   # `rules.line`: its longest text, its text for no rule, and what stands between two rules
HP_FLOORS = (35, 40, 50, 60, 70)             # percent of the team HP below which auto-wave stops (35 is the lowest that the service takes)
ALWAYS = '--shield-rule'                      # the rule that `rules.line` always names when it is set
LEFT_OUT = ('--move-time-ms', '--beam', '--max-path', '--start', '--end', '--arena')   # typed 469 times in the recorded commands; the PC tools do the same by themselves today (the design, section 2.4)


def _steps(first, last, word, exact=False):
    return [dict(value=f'{n}' if exact else f'{n}+', label=str(n), part='exactly' if exact else 'at least', short=f'{word} ={n}' if exact else f'{word} {n}+') for n in range(first, last + 1)]


def _colours():
    return [dict(value=value, label=label) for value, label in COLOURS]


# The ONE table. `id`: the option of spin.sh, or the field of `session/start`. `flag`: the option of spin.sh that a field stands for. `where`: `wave` (a rule of a wave: a flag), `session` (a
# field of a session start) or `service` (the service decides it, or does not take it). `why`: one line for the reader. A class A row has `title` and `choices` (the team list is made at each call:
# `teams`), a class A rule of a wave also `group`, `kind` (`one`: one value of the choices or not set; `set`: one or more values, joined with `join` in the order of the list) and its words for
# `rules.line`: `short` of each choice (kind `one`) or of the row (kind `set`), and `word` for a value that another call set and that is no choice.
TABLE = (
    # ---- the rules of a wave: rules.FLAGS ------------------------------------------------------------------------------------------
    dict(id='--first-combos', cls=A, where='wave', title='Combos, first batch', group='enemy', kind='one', word='first', choices=_steps(4, 8, 'first') + _steps(4, 8, 'first', exact=True),
         why='for a combo shield. `max` and the targets outside 4 to 8 are class B (9+ and 3+ were typed 5 times in 715 commands)'),
    dict(id='--total-combos', cls=A, where='wave', title='Combos, whole move', group='enemy', kind='one', word='total',
         choices=_steps(5, 10, 'total') + [dict(value='max', label='most', short='total most')], why='the whole move; `max` = as many as the search finds'),
    dict(id='--first-wave-have', cls=A, where='wave', title='Must clear, 1st batch', group='enemy', kind='set', join=',', short='must', choices=_colours(), why='three-colour and five-colour shields'),
    dict(id='--first-wave-no', cls=A, where='wave', title='Never in 1st batch', group='enemy', kind='set', join=',', short='never', choices=_colours(), why='a colour that must not clear in the first batch'),
    dict(id='--clear-all', cls=A, where='wave', title='Clear ALL of a colour', group='enemy', kind='set', join=',', short='every', choices=_colours(), why='every rune of a colour in the first batch'),
    dict(id='--shield-rule', cls=A, where='wave', title='Shielded runes', group='enemy', kind='one', word='shield:',
         choices=[dict(value='clear_all', label='clear all', short='shield: clear all'), dict(value='keep_one', label='keep 1', short='shield: keep 1'), dict(value='keep:2', label='keep 2', short='shield: keep 2'),
                  dict(value='keep:3', label='keep 3', short='shield: keep 3'), dict(value='clear_none', label='clear none', short='shield: clear none')],
         why='never a default, never a field of a session, never carried to the next wave. `keep:4` to `keep:9` are class B (never typed)'),
    dict(id='--overlay', cls=A, where='wave', title='Green grid 結界地型', group='enemy', kind='one', word='overlay', choices=[dict(value='grid', label='only 1st batch clears', short='grid')],
         why='work order 164: the word of the user that the enemy text names 結界地型. The PC sees the grid by itself; the row is for a board on which it does not. It goes with every other row'),
    dict(id='--max-moves', cls=A, where='wave', title='Shorter path', group='path', kind='one', word='path', choices=[dict(value=str(n), label=str(n), short=f'path {n}') for n in (12, 16, 24, 32, 48)],
         why='it can only make the path shorter: the one rule that is about the path and not about the enemy'),
    dict(id='--first-attr-combos', cls=B, where='wave', why='a second combo row when a wave needs it'),
    dict(id='--first-runes', cls=B, where='wave', why='never used live; not with the two combo options'),
    dict(id='--first-wave-have-enhanced', cls=B, where='wave', why='it needs marked enhanced runes'),
    dict(id='--stop-rows', cls=B, where='wave', why='no recorded use; first in preview'),
    dict(id='--combo-policy', cls=B, where='wave', why='`auto` is the default that the service adds by itself; no recorded use of `off`'),
    dict(id='--move-time-ms', cls=C, where='wave', why='a longer time opens a path that the game cuts; the old use (a short path) is --max-moves. Below 5000 it can come later with the time-cut icon'),
    dict(id='--beam', cls=C, where='wave', why='a search internal: it switches the ladder and the combo policy off'),
    dict(id='--max-path', cls=C, where='wave', why='a search internal, as --beam'),
    dict(id='--start', cls=C, where='wave', why='a cell of one board; the PC reads the marks'),
    dict(id='--end', cls=C, where='wave', why='a cell of one board; the PC reads the marks'),
    dict(id='--stop-cell', cls=C, where='wave', why='cells of one board'),
    dict(id='--no-end-cell', cls=C, where='wave', why='cells of one board; the service uses it for another plan'),
    dict(id='--enhanced-cell', cls=C, where='wave', why='cells of one board: a matter of the board editor'),
    dict(id='--dissolve-later', cls=C, where='wave', why='a cell of one board, and a kind without a live proof'),
    dict(id='--shock-bases', cls=C, where='wave', why='true for one board only: the order of its shocked cells'),
    dict(id='--l-groups', cls=C, where='wave', why='a mechanic that was never proven live'),
    dict(id='--squares', cls=C, where='wave', why='a mechanic that was never proven live'),
    dict(id='--colour-runes', cls=C, where='wave', why='a mechanic that was never proven live'),
    # ---- the fields of a session start (server.FIELDS), with the options of spin.sh that they stand for (rules.SESSION) -------------------------
    dict(id='team', flag='--team', cls=A, where='session', title='Team', none='No profile', why='only the IDs that the service accepts (team_profile.for_tools); the label is the ID: a profile holds names of cards'),
    dict(id='speed', cls=A, where='session', title='Search', choices=[dict(value='fast', label='Fast'), dict(value='full', label='Full')], why='no check depends on the speed'),
    dict(id='hp_floor', cls=A, where='session', title='Auto stops below', choices=[dict(value=n, label=f'{n} %') for n in HP_FLOORS], default=HP_FLOORS[0], why='it can only stop more'),
    dict(id='arena', flag='--arena', cls=B, where='session', why='the service sees the arena on the frame'),
    dict(id='defender', flag='--defender', cls=B, where='session', why='the read step names it, with the choices of work order 138'),
    dict(id='use_team_ignores', flag='--use-team-ignores', cls=B, where='session', why='it LOOSENS a demand of the enemy: an owner decision of its own'),
    dict(id='stage', cls=B, where='session', why='free text for the log; a list of the stage plans can come later'),
    dict(id='mode', cls=C, where='session', why='no choice of a list: the keys Plan and Auto say it with each wave step'),
    dict(id='flags', cls=C, where='session', why='no rule at Start: each wave starts plain, and the rules of a wave come with session/rules'),
    # ---- what the service decides itself (rules.ALWAYS) or does not take (rules.NOT_HERE) ---------------------------------------------
    dict(id='--dry', cls=C, where='service', why='the service never touches. NO TOUCH is a switch of the app, not a field of a request'),
    dict(id='--no-final', cls=C, where='service', why='the service decides'),
    dict(id='--team-incomplete-ok', cls=C, where='service', why='the decision of the commander on the PC'),
    dict(id='--sticky', cls=C, where='service', why='a kind of board without a live proof'),
    dict(id='--shocked-series', cls=C, where='service', why='it names files'),
)
# The pairs of class A rules that cannot go together. `same_value`: the two sets cannot share a value; `both`: the two options cannot both be set (no such pair today). spin.sh and
# rules.check_flags accept these two pairs: `session/rules` refuses them (the stricter option of the design, section 4.2); the calls of before are not changed.
NOT_TOGETHER = (
    dict(ids=['--first-wave-have', '--first-wave-no'], rule='same_value', phone="One colour cannot be 'must clear' and 'never' in the first batch."),
    dict(ids=['--clear-all', '--first-wave-no'], rule='same_value', phone="One colour cannot be 'clear all' and 'never' in the first batch."),
)
_ROWS = {name: row for row in TABLE for name in (row['id'], row.get('flag')) if name}
_NAMES = {'water': 'w', 'fire': 'f', 'wood': 'g', 'light': 'l', 'dark': 'd', 'heart': 'h'}   # rules.TYPES takes the words too


class NotTaken(Exception):
    """A set of rules that `session/rules` does not take. OPTION: the flag at fault (the first one), or None."""
    def __init__(self, option, text):
        super().__init__(text)
        self.option, self.text = option, text


def row(name):
    """The row of an option of spin.sh or of a field of a session start, or None."""
    return _ROWS.get(name) if isinstance(name, str) else None


def cls(name):
    """The class (A, B or C) of an option of spin.sh or of a field of a session start, or None: nobody classed it."""
    return (row(name) or {}).get('cls')


def wave_rows():
    return [r for r in TABLE if r['cls'] == A and r['where'] == 'wave']


def title(name):
    return (row(name) or {}).get('title')


def teams():
    """The IDs of the team profiles that a session start accepts (core.Bridge.start asks team_profile.for_tools in the same way)."""
    out = []
    for name in team_profile.ids():
        try:
            team_profile.for_tools(name, False)
        except (ValueError, OSError):
            continue
        out.append(name)
    return out


def listing(speed='full', team_ids=None):
    """`options` of `GET /v1/options`: the class A part of the table, with its version (a hash of the rest: it changes when a title, a choice or a rule changes). SPEED: the search of a session
    that names none. TEAM_IDS: the team list (tests); else the profiles that the service accepts now."""
    session = []
    for r in TABLE:
        if r['cls'] != A or r['where'] != 'session':
            continue
        if r['id'] == 'team':
            choices, default = [dict(value=None, label=r['none'])] + [dict(value=name, label=name) for name in (teams() if team_ids is None else team_ids)], None
        else:
            choices, default = [dict(c) for c in r['choices']], r.get('default', speed)
        session.append(dict(id=r['id'], title=r['title'], choices=choices, default=default))
    wave = [dict({k: r[k] for k in ('id', 'title', 'group', 'kind', 'join', 'short') if k in r}, choices=[dict(c) for c in r['choices']]) for r in wave_rows()]
    out = dict(session=session, wave=wave, not_together=[dict(pair, ids=list(pair['ids'])) for pair in NOT_TOGETHER], presets=[])
    return dict(version=sha256(json.dumps(out, sort_keys=True).encode()).hexdigest()[:12], **out)


def _members(value):
    """The colours of a set value as letters, as they were written (rules.TYPES: letters or words)."""
    return [_NAMES.get(part, part) for part in value.split(',')]


def valid(flags):
    """FLAGS of `session/rules` have the form of a request: an object of short names and short texts. Else a ValueError (status 400). What the names and the texts say is judged by `check`."""
    if not isinstance(flags, dict):
        raise ValueError('flags: an object of flag names and texts')
    for name, value in flags.items():
        if len(name) > 40:
            raise ValueError('flags: a name of at most 40 characters')
        if not isinstance(value, str) or len(value) > 80:
            raise ValueError(f'flags: the value of {name[:40]} is a text of at most 80 characters')


def check(flags):
    """FLAGS of `session/rules` as the service takes them, or NotTaken: only class A rules of a wave, each value a choice of its row (a set: one or more choices, each one time, in the order of
    the list), no pair of NOT_TOGETHER, and nothing that rules.check_flags refuses. A ValueError is a request that is not valid (status 400)."""
    valid(flags)
    for name, value in flags.items():
        r = row(name)
        if r is None or r['cls'] != A or r['where'] != 'wave' or name != r['id']:
            raise NotTaken(name, f'{name} is no rule of a wave that the app can choose' + (f' (class {r["cls"]}: {r["why"]})' if r else ''))
        allowed = [c['value'] for c in r['choices']]
        if r['kind'] == 'one' and value not in allowed:
            raise NotTaken(name, f'the value of {name} is no choice of the list')
        if r['kind'] == 'set' and value.split(r['join']) != [v for v in allowed if v in value.split(r['join'])]:
            raise NotTaken(name, f'the value of {name} is not one or more choices of the list, each one time, in the order of the list')
    for pair in NOT_TOGETHER:
        one, two = (flags.get(name) for name in pair['ids'])
        if one is not None and two is not None and (pair['rule'] == 'both' or set(one.split(',')) & set(two.split(','))):
            raise NotTaken(pair['ids'][0], f'{pair["ids"][0]} and {pair["ids"][1]} cannot go together ({pair["rule"]}): {pair["phone"]}')
    try:
        return rules.check_flags(flags)
    except ValueError as error:
        named = re.search(r'--[a-z-]+', str(error))
        raise NotTaken(named[0] if named else None, str(error)) from error


def in_order(flags):
    """FLAGS of a typed command as the list writes them: the members of a set as letters, each one time, in the order of the list. Nothing else changes: `check` judges the result."""
    out = {}
    for name, value in flags.items():
        r = row(name) or {}
        order = [c['value'] for c in r.get('choices', ())] if r.get('kind') == 'set' else []
        out[name] = r['join'].join(v for v in order if v in _members(value)) if order and set(_members(value)) <= set(order) else value
    return out


def _set_text(value):
    """The colours of a set in a few words: up to three by name, the five colours of a shield, all six, or the ones that are missing."""
    have = set(_members(value))
    names = [label for letter, label in COLOURS if letter in have]
    if len(names) <= 3:
        return ', '.join(names) if names else value[:12]
    if len(names) == 6:
        return 'all 6'
    return '5 colours' if have == set(FIVE) else 'all but ' + ', '.join(label for letter, label in COLOURS if letter not in have)


def _said(flags):
    """FLAGS without `--combo-policy=auto`: it is no rule. spin.sh added it to each command that pins no search, and the service adds it in the same way when the flags do not have it."""
    return {name: value for name, value in flags.items() if (name, value) != ('--combo-policy', 'auto')}


def parts(flags):
    """The rules FLAGS ({name: text}) as short texts, in the order of the list. A flag that the list does not offer (another call set it) is counted in the last text: it is never left out."""
    out = []
    for r in wave_rows():
        value = flags.get(r['id'])
        if value is None:
            continue
        if r['kind'] == 'set':
            out.append(f'{r["short"]}: {_set_text(value)}')
        else:
            out.append(next((c['short'] for c in r['choices'] if c['value'] == value), f'{r["word"]} {value[:12]}'))
    others = sum(cls(name) != A or row(name)['where'] != 'wave' for name in _said(flags))
    return out + ([f'other: {others}'] if others else [])


def line(flags):
    """`rules.line`: the rules of a wave in at most 40 characters for the status line of the app; `plain` for no rule. More rules than fit: the first ones and `+N` for the rest.
    The shield rule is never one of the rest (ALWAYS: a wrong shield rule hurts the most, and the owner must read it at each plan): it stands before the `+N`."""
    texts = parts(flags)
    if not texts:
        return PLAIN
    named = [t for t in texts if ALWAYS in flags and t == parts({ALWAYS: flags[ALWAYS]})[0]]
    for kept in range(len(texts), -1, -1):
        shown = texts[:kept] + [t for t in named if t not in texts[:kept]]
        text = JOIN.join(shown) + (f'{JOIN}+{len(texts) - len(shown)}' if len(shown) < len(texts) else '')
        if shown and (len(text) <= LINE or kept <= 1 and not named):
            return text[:LINE]


def enemy(flags):
    """True when FLAGS hold a rule about the enemy: every flag but a class A rule of the group `path`. A plain wave and a wave with only `path` rules have nothing to check after a doubt."""
    return any((row(name) or {}).get('group') != 'path' for name in _said(flags))


# ---- the recorded commands (the table "before" of work order 154) -------------------------------------------------------------------
def offered(name, value):
    """True when the option NAME with VALUE of a typed command is a choice of the app: a class A rule with a value of its choices (a set in any order), the team of the list."""
    r = row(name)
    if r is None or r['cls'] != A:
        return False
    if r['id'] == 'team':
        return value in teams()
    if r['where'] != 'wave':
        return False
    allowed = [c['value'] for c in r['choices']]
    return value in allowed if r['kind'] == 'one' else bool(value) and set(_members(value)) <= set(allowed)


def covered(option, loose=False):
    """True when a typed command needs nothing for OPTION (`--name=value`) that the app does not offer: a choice (`offered`), an option that the service decides itself (rules.ALWAYS), or the
    default that spin.sh adds (`--combo-policy=auto`). LOOSE: every --first-combos target but `max` counts (the count of the design)."""
    name, _, value = option.partition('=')
    return offered(name, value) or name in rules.ALWAYS or option == '--combo-policy=auto' or (loose and name == '--first-combos' and value != 'max')


def commands(root):
    """[(folder, name, [options])] of every recorded spin.sh command: the lines `NAME | guarded spin OPTIONS | NAME.log` of the actions.log files under ROOT (phone/screenshots). Not the run
    folders of the service itself (a folder with bridge.jsonl; the folders `bridge` and `emulator`): the service wrote these lines, nobody typed them."""
    import replay_session
    out = []
    for log in sorted(Path(root).rglob('actions.log')):
        folder = log.parent.relative_to(root)
        if not log.is_file() or folder.parts[:1] in (('bridge',), ('emulator',)) or (log.parent / 'bridge.jsonl').is_file():
            continue
        try:
            text = log.read_text(encoding='utf-8', errors='replace')
        except OSError:
            continue
        for raw in text.splitlines():
            fields = [p.strip() for p in raw.split(' | ')]
            typed = re.fullmatch(r'guarded spin(?: (?!exit\b)(.*))?', fields[2]) if len(fields) >= 3 else None
            if typed:
                out.append((folder.as_posix(), fields[1], replay_session.tokens(typed[1] or '')))
    return out


def recorded(found):
    """The table of the recorded commands FOUND (`commands`): how many have only choices of the app, as typed and with the options of LEFT_OUT left out, and what the others have."""
    count = lambda loose, out=(): sum(all(covered(o, loose) for o in options if o.partition('=')[0] not in out) for _, _, options in found)   # noqa: E731
    lines = [f'{len(found)} recorded spin.sh commands in {len({f for f, _, _ in found})} actions.log files of {len({f.split("/")[0] for f, _, _ in found})} top folders',
             f'only choices of the app (class A options with class A values), as typed: {count(False)} (with every --first-combos target but `max`, as the design counted: {count(True)})',
             f'the same when {", ".join(LEFT_OUT)} are left out: {count(False, LEFT_OUT)} ({count(True, LEFT_OUT)})']
    rest, typed = Counter(), Counter()
    for _, _, options in found:
        typed.update(o.partition('=')[0] for o in options if o.partition('=')[0] in LEFT_OUT)
        missing = sorted({o if cls(o.partition('=')[0]) == A else o.partition('=')[0] for o in options if o.partition('=')[0] not in LEFT_OUT and not covered(o)})
        if missing:
            rest[' '.join(missing)] += 1
    lines.append('typed options that are left out: ' + ', '.join(f'{name} {n}' for name, n in typed.most_common()) + f'; commands with one of them: {sum(any(o.partition("=")[0] in LEFT_OUT for o in options) for _, _, options in found)}')
    lines.append(f'what the other {sum(rest.values())} commands have that the app does not offer:')
    return '\n'.join(lines + [f'  {n:4d}  {what}' for what, n in rest.most_common()])


def fields_of(options):
    """(fields of a session start, options that the service does not take) of the typed OPTIONS of spin.sh."""
    fields, flags, left = {}, {}, []
    for option in options:
        name, _, value = option.partition('=')
        if name in rules.FLAGS:
            flags[name] = value
        elif name in ('--team', '--defender'):
            fields[name[2:]] = value
        elif name in ('--arena', '--use-team-ignores'):
            fields[name[2:].replace('-', '_')] = True
        elif name not in rules.ALWAYS:
            left.append(option)
    return dict(fields, flags=flags), left


def left_out(service, app, todo, after_each=lambda rows: None):
    """For each recorded command of TODO ([(folder, name, options, path of its planning frame)]) with an option of LEFT_OUT: the plan of the service for the planning frame with the typed options,
    and the plan without the options of LEFT_OUT (a new session for each; in the arena the read step first, with the typed defender or `unlisted`). GO and END marks: five captures of the same
    picture. Returns the rows."""
    import shutil
    import replay_client
    rows = []

    def plan(raw, fields):
        try:
            return asked(raw, fields)
        except ValueError as error:   # a status that is not 200 (a session start that the service refuses, a fault)
            return dict(code='status_' + str(error)[:3], text=str(error)[:200])

    def asked(raw, fields):
        app.start(**fields)
        marks = iter(range(2, 99))
        if replay_client.arena(raw):
            read = app.read(replay_client.another(raw, next(marks)), fields.get('defender', 'unlisted'))
            if 'refused' in read:
                return dict(code='read:' + read['refused']['code'], text=read['refused']['text'][:200])
        answer = app.plan(replay_client.another(raw, next(marks)))
        if 'need' in answer:
            answer = app.plan(*[replay_client.another(raw, next(marks)) for _ in range(answer['need']['frames'])])
        shutil.rmtree(service.bridge.session.folder, ignore_errors=True)   # a frame has 1.9 MB
        service.bridge.session.folder.mkdir()
        if 'plan' not in answer:
            refused = answer.get('refused') or dict(code='need', text=str(answer.get('need')))
            return dict(code=refused['code'], text=refused['text'][:200])
        return dict(code='plan', path=answer['path'], first=answer['first_batch']['combos'], combos=answer['combos'], moves=answer['moves'])

    for folder, name, options, path in todo:
        raw = path.read_bytes()
        raw = replay_client.seam.decode(raw)[0] if raw.startswith(b'\x89PNG') else raw
        fields, left = fields_of(options)
        row_ = dict(name=f'{folder}/{name}', typed=sorted(o for o in options if o.partition('=')[0] in LEFT_OUT), not_taken=left)
        without = dict({k: v for k, v in fields.items() if k != 'arena'}, flags={k: v for k, v in fields['flags'].items() if k not in LEFT_OUT})
        row_['with'], row_['without'] = plan(raw, fields), plan(raw, without)
        both = row_['with']['code'] == row_['without']['code'] == 'plan'
        row_['verdict'] = ('same path' if row_['with']['path'] == row_['without']['path'] else 'other path') if both else 'same refusal' if row_['with']['code'] == row_['without']['code'] else 'other answer'
        rows.append(row_)
        after_each(rows)
        show = lambda a: f'{a["first"]}/{a["combos"]} combos, {a["moves"]} moves' if a['code'] == 'plan' else a['code']   # noqa: E731
        print(f'{row_["name"]} | {" ".join(row_["typed"])} | with: {show(row_["with"])} | without: {show(row_["without"])} | {row_["verdict"]}', flush=True)
    return rows


def left_out_table(rows):
    """The table of the rows of `left_out`: by the options that were left out, how often the plan is the same, and how the combos differ where it is not."""
    out = [f'{len(rows)} recorded commands with an option of {", ".join(LEFT_OUT)} and their planning frame']
    groups = {}
    for r in rows:
        groups.setdefault(' '.join(sorted({o.partition('=')[0] for o in r['typed']})), []).append(r)
    for key, mine in sorted(groups.items(), key=lambda g: -len(g[1])):
        verdicts = Counter(r['verdict'] for r in mine)
        out.append(f'  {key}: {len(mine)}: ' + ', '.join(f'{v} {n}' for v, n in verdicts.most_common()))
        other = [r for r in mine if r['verdict'] == 'other path']
        if other:
            total = Counter((r['without']['combos'] > r['with']['combos']) - (r['without']['combos'] < r['with']['combos']) for r in other)
            first = Counter((r['without']['first'] > r['with']['first']) - (r['without']['first'] < r['with']['first']) for r in other)
            moves = sorted(r['without']['moves'] - r['with']['moves'] for r in other)
            out.append(f'      other path, without the options: combos of the whole move more {total[1]}, equal {total[0]}, fewer {total[-1]}; of the first batch more {first[1]}, equal {first[0]}, fewer {first[-1]}; '
                       f'moves of the path: median {moves[len(moves) // 2]:+d}, {moves[0]:+d} to {moves[-1]:+d}')
        answers = Counter(f'{r["with"]["code"]} -> {r["without"]["code"]}' for r in mine if r['verdict'] in ('other answer', 'same refusal'))
        if answers:
            out.append('      no plan on one side or on both (with -> without): ' + ', '.join(f'{k} {n}' for k, n in answers.most_common()))
    return '\n'.join(out)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    p.add_argument('--recorded', action='store_true')
    p.add_argument('--left-out', action='store_true')
    p.add_argument('--left-out-table', type=Path, nargs='+', metavar='FILE')
    p.add_argument('--part', metavar='I/N')
    p.add_argument('--only', metavar='TEXT')
    p.add_argument('--states', type=int, default=None, help='the work of one search (default: replay_session.WORK_STATES)')
    p.add_argument('--scans', type=Path, metavar='FILE', help='keep the text readings of the frames for the next run (the read step of the arena)')
    p.add_argument('--json', type=Path)
    a = p.parse_args(argv)
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if a.left_out_table:
        print(left_out_table([row_ for file in a.left_out_table for row_ in json.loads(file.read_text(encoding='utf-8'))]))
        return 0
    import replay_session
    replay_session.use_main_folder_data()
    root = replay_session.data_root()
    found = commands(root)
    if a.recorded:
        print(recorded(found))
        if a.json:
            a.json.write_text(json.dumps(found, ensure_ascii=False), encoding='utf-8')
        return 0
    if a.left_out:
        import os
        import tempfile
        import auto_stops
        import clock as clocks
        import replay_client
        if os.environ.get('TOS_REVIEW'):   # a builder worktree has no saved answers of the user
            import known_states
            known_states.REVIEW = Path(os.environ['TOS_REVIEW'])
        todo = [(folder, name, options, root / folder / f'{name}.ref.raw') for folder, name, options in found if any(o.partition('=')[0] in LEFT_OUT for o in options)]
        todo = [t for t in todo if t[3].is_file() and (not a.only or a.only in f'{t[0]}/{t[1]}')]
        todo = todo[int(a.part.split('/')[0])::int(a.part.split('/')[1])] if a.part else todo
        save = auto_stops.remember(a.scans) if a.scans else lambda: None

        def keep(rows):
            save()
            if a.json:
                a.json.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding='utf-8')
        speeds = dict(full=(('--search-ms=0', f'--search-states={a.states or replay_session.WORK_STATES}'), None))
        with tempfile.TemporaryDirectory(prefix='bridge-options-') as runs, replay_client.Service(Path(runs), clock=clocks.Hand(), speeds=speeds) as service:
            rows = left_out(service, service.app(), todo, keep)
        print(left_out_table(rows))
        return 0
    p.print_help()
    return 0


if __name__ == '__main__':
    sys.exit(main())
