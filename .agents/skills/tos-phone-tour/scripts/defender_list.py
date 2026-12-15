"""The arena defender list (work order 90): one tracked file, `plans/arena/defenders.json`, that says per defender or rule what the move must do. No device imports.

  defender_list.py [FILE ...]        validate the list (no path = plans/arena/defenders.json); --schema prints its JSON Schema
  defender_list.py list              the keys, the names and the route of every entry
  defender_list.py show NAME         one entry as the operator instruction (NAME = a key or any name of the entry, spaces and dots ignored)
  defender_list.py icon LABEL        the entries that an icon label of defender.py (`puzzle`, `clear_all:l`, `puzzle+combo_floor:6@side`) points to

`status.py`, `turn.py` and `spin.sh` print the entry of the defender they recognise as the next instruction (`--defender NAME` names it; an icon points to
the rule entries). A defender that the list cannot name prints READ_DEFENDER: long-press the enemy, read the text, name it with --defender NAME or say
`--defender unlisted` (the read text then belongs in this list). The list never adds a flag to a move; only an entry with the route `stop` or `hand` stops a tool.
Unknown or unproven facts carry the status `text only` or `unproven` (never written as proven).
"""
import argparse
import fnmatch
import json
import re
import sys
from pathlib import Path

import stage_plan
from stage_plan import obj, arr, num, string, TEXT, FLAGS

PATH = Path(__file__).resolve().parents[1] / 'plans' / 'arena' / 'defenders.json'
SCHEMA_FILE = Path(__file__).resolve().parents[1] / 'plans' / 'schema' / 'arena-defenders.json'
READ = 'READ_DEFENDER'
UNLISTED = 'unlisted'

LONG = string(r'[^\s\x00-\x1f][^\x00-\x1f]{0,1999}')
KEY = string(r'[a-z0-9][a-z0-9-]{0,39}')
READING = dict(type='string', enum=['frame', 'ocr', 'summary'])
STATUS = dict(type='string', enum=['phone-proven', 'text only', 'unproven'])
IGNORE_STATUS = dict(type='string', enum=['proven', 'greyed_only', 'proven_not', 'unknown'])
FLAG = string(r'--[a-z][a-z0-9-]*(?:=[A-Za-z0-9:,.+_-]+)?')
ROUTES = ['tool', 'tool+hand', 'hand', 'stop']
ALL_FLAGS = dict(FLAGS, **{'total-combos': r'(?:0?[1-9]|[1-9][0-9])\+|max'})   # spin.sh and turn.py also take --total-combos (a stage plan does not)

RULE_TEXT = obj(dict(text=LONG, source=TEXT, reading=READING))
MOVE = obj(dict(route=dict(type='string', enum=ROUTES), flags=arr(FLAG), status=STATUS, instruction=LONG, evidence=arr(LONG)))
IGNORE = obj(dict(item=TEXT, profile_key={'type': ['string', 'null'], 'pattern': '^[a-z0-9][a-z0-9-]{0,39}$'}, status=IGNORE_STATUS, evidence=arr(LONG)))
HAND = obj(dict(case=LONG, why=LONG))
ENTRY = obj(dict(key=KEY, kind=dict(type='string', enum=['defender', 'rule']), names=arr(TEXT, 1), rule_text=arr(RULE_TEXT, 1), icons=arr(TEXT),
                 shape_variant=dict(type='string', enum=['loose', 'strict']), move=MOVE, ignores=arr(IGNORE), hand_off=arr(HAND), lessons=arr(LONG)),
                ['key', 'kind', 'names', 'rule_text', 'icons', 'move', 'ignores', 'hand_off', 'lessons'])
SCHEMA = obj(dict(version=dict(type='integer', enum=[1]), id=dict(type='string', enum=['arena-defenders']), team=string(r'[a-z0-9][a-z0-9-]{0,47}'), name=TEXT,
                  note=LONG, sources=arr(TEXT, 1), entries=arr(ENTRY, 1)))


class ListError(ValueError):
    pass


def normal(text):
    """A name for the comparison: lower case, no spaces, no middle dots."""
    return re.sub(r'[\s\u2027\u00b7\u30fb.,:;()\uff08\uff09]+', '', (text or '').lower())


def load(path=PATH):
    """Validate the list and return it. Raises ValueError with the reason."""
    path = Path(path)
    data = json.loads(path.read_text(encoding='utf-8-sig'), object_pairs_hook=stage_plan.unique)
    stage_plan.check(data, SCHEMA, 'defenders')
    keys = [e['key'] for e in data['entries']]
    if len(keys) != len(set(keys)):
        raise ListError('defenders: a key twice')
    seen = {}
    for e in data['entries']:
        for n in [e['key'], *e['names']]:
            if normal(n) in seen and seen[normal(n)] != e['key']:
                raise ListError(f'defenders: the name {n!r} belongs to {seen[normal(n)]} and {e["key"]}')
            seen[normal(n)] = e['key']
        move = e['move']
        for flag in move['flags']:   # the same flags a stage plan may carry (C,R a cell, X a colour, N a number)
            name, _, value = flag[2:].partition('=')
            if name in ('dissolve-later', 'stop-cell', 'start', 'end'):
                if not re.fullmatch(r'(?:C,R|[0-5],[0-4])(?:\+(?:C,R|[0-5],[0-4]))*', value):
                    raise ListError(f'{e["key"]}: the flag {flag} has no cell')
                continue
            if name not in ALL_FLAGS:
                raise ListError(f'{e["key"]}: the flag {flag} is not a solver flag of the tools')
            probe = re.sub(r'\bX\b', 'd', value).replace('N+', '6+').replace('=N', '=6') if value else ''
            probe = '6+' if value in ('N+',) else '6' if value == 'N' else probe
            if not re.fullmatch(ALL_FLAGS[name], probe):
                raise ListError(f'{e["key"]}: the value of {flag} does not fit the flag')
        token = re.compile(r'\bw?[0-9]|battle|wave|frame|\.png|\.md|\.txt|actions\.log|W[0-9]')
        if move['status'] == 'phone-proven' and not (move['evidence'] and any(token.search(s) for s in move['evidence'])):
            raise ListError(f'{e["key"]}: phone-proven needs evidence that names the battle, the wave or the frame')
        for ig in e['ignores']:
            if ig['status'] == 'proven' and not (ig['evidence'] and any(token.search(s) for s in ig['evidence'])):
                raise ListError(f'{e["key"]}: a proven ignore needs evidence that names the battle, the wave or the frame')
            if ig['status'] in ('greyed_only', 'proven_not') and not ig['evidence']:
                raise ListError(f'{e["key"]}: an ignore with the status {ig["status"]} needs its evidence')
        if move['route'] in ('hand', 'stop') and not e['hand_off']:
            raise ListError(f'{e["key"]}: the route {move["route"]} needs a hand_off entry that says why')
        if move['route'] == 'tool+hand' and not e['hand_off']:
            raise ListError(f'{e["key"]}: the route tool+hand needs a hand_off entry that says when the hand is needed')
        if e['kind'] == 'rule' and not e['icons']:
            raise ListError(f'{e["key"]}: a rule entry needs the icons it is found by')
        if 'shape_variant' in e and not any(ig['profile_key'] == 'shape-shield' for ig in e['ignores']):
            raise ListError(f'{e["key"]}: a shape rule needs the ignore entry shape-shield')
    _check_profile(data)
    return data


def _check_profile(data):
    """Every ignore that names a profile key says what the team profile says (the list never claims more than the profile)."""
    import team_profile
    if not team_profile.exists(data['team']):
        raise ListError(f'defenders: the team profile {data["team"]!r} does not exist')
    profile = team_profile.load(team_profile.path_of(data['team']))
    where = {e['key']: name for name in ('proven', 'greyed_only', 'proven_not') for e in profile['ignores'][name]}
    for e in data['entries']:
        for ig in e['ignores']:
            key = ig['profile_key']
            if key is None:
                if ig['status'] != 'unknown':
                    raise ListError(f'{e["key"]}: an ignore without a profile key has the status unknown')
                continue
            if key not in where:
                raise ListError(f'{e["key"]}: the profile {data["team"]} has no ignore {key!r}')
            if where[key] != ig['status']:
                raise ListError(f'{e["key"]}: the ignore {key!r} is {ig["status"]} here and {where[key]} in the profile')


_CACHE = {}


def current():
    if PATH not in _CACHE:
        _CACHE[PATH] = load(PATH)
    return _CACHE[PATH]


def entry(data, key):
    return next((e for e in data['entries'] if e['key'] == key), None)


def lookup(name, data=None):
    """The entry that NAME names (a key, or a name of the entry; spaces and dots ignored; a part of a name counts when it is two or more characters and names ONE entry).
    Returns the entry, or None. Raises ListError when the name fits several entries."""
    data = data or current()
    want = normal(name)
    if not want:
        return None
    exact = [e for e in data['entries'] if want in {normal(e['key']), *(normal(n) for n in e['names'])}]
    if len(exact) == 1:
        return exact[0]
    if len(exact) > 1:
        raise ListError(f'the name {name!r} fits several entries: ' + ', '.join(e['key'] for e in exact))
    if len(want) < 2:
        return None
    part = [e for e in data['entries'] if any(want in normal(n) for n in e['names'])]
    if len(part) > 1:
        raise ListError(f'the name {name!r} fits several entries: ' + ', '.join(e['key'] for e in part) + ' (give more of the name)')
    return part[0] if part else None


def parts(label):
    """The icon labels of one reading label (`puzzle+combo_floor:6@side` -> the whole label and each part)."""
    label = label or ''
    return [label, *dict.fromkeys(p for p in label.split('+') if p)]


def by_icon(label, data=None):
    """The entries that the icon label of a reading points to (entry.icons are patterns: `clear_all:*`, `puzzle+*`). `unknown`, `none` and a label without a match give []."""
    data = data or current()
    found = []
    for e in data['entries']:
        if e['kind'] != 'rule':
            continue
        if any(fnmatch.fnmatchcase(p, pattern) for pattern in e['icons'] for p in parts(label)):
            found.append(e)
    return found


def lines(e, team=None, short=False):
    """The entry as the operator instruction (a list of lines, no newline inside)."""
    m = e['move']
    out = [f'DEFENDER_LIST {e["key"]} ({e["kind"]}; {" / ".join(e["names"][:2])}): route={m["route"]} status={m["status"]}'
           + (f' flags: {" ".join(m["flags"])}' if m['flags'] else ' flags: none')]
    out.append('  NEXT: ' + m['instruction'])
    if short:
        return out
    for r in e['rule_text']:
        out.append(f'  TEXT ({r["reading"]}): {r["text"]}')
    for ig in e['ignores']:
        out.append(f'  IGNORE {ig["item"]}: {ig["status"]}' + (f' (profile {ig["profile_key"]})' if ig['profile_key'] else '') + (' - ' + '; '.join(ig['evidence']) if ig['evidence'] else ''))
    for h in e['hand_off']:
        out.append(f'  HAND-OFF {h["case"]}: {h["why"]}')
    for s in e['lessons']:
        out.append(f'  LESSON {s}')
    return out


def read_text(why):
    return (f'{READ}: {why}. Long-press the enemy (540,620) and read the skill text, then continue with --defender NAME '
            f'(a name or key of `defender_list.py list`) or --defender {UNLISTED} when the list has no entry; an unlisted rule belongs in plans/arena/defenders.json.')


def next_lines(label, name=None, data=None):
    """What a tool prints as the next instruction. LABEL is the icon label of the reading (or None when the screen gave none), NAME the defender that
    the operator named (--defender). Returns (lines, entry or None, read_defender: bool). A name that no entry has raises ListError."""
    data = data or current()
    if name and normal(name) == UNLISTED:
        return [f'DEFENDER_READ: the operator read the text and says the list has no entry for it (--defender {UNLISTED}); the icon reading stays what it says'], None, False
    if name:
        e = lookup(name, data)
        if e is None:
            raise ListError(f'--defender {name!r}: no entry of that name (defender_list.py list shows them; --defender {UNLISTED} when there is none)')
        out = lines(e)
        icons = by_icon(label, data) if label else []
        others = [x for x in icons if x['key'] != e['key']]
        if others and e['kind'] == 'defender':
            out.append('  NOTE the icon points to ' + ', '.join(x['key'] for x in others) + ': the entry of the NAME decides')
        return out, e, False
    if not label or label.split('+')[0] in ('unknown', 'none', '?'):
        return [read_text('the icon of this defender is ' + (label or 'not read') + ' and no name was given')], None, True
    found = by_icon(label, data)
    if not found:
        return [read_text(f'no entry of the list is found by the icon {label}')], None, True
    out = []
    for e in found:
        out += lines(e, short=True)
    out.append(f'  (icon {label}; the text of the wave decides: name the defender with --defender NAME for the full entry)')
    return out, found[0], False


# --total-combos is NOT here: the floor of a combo side mark is an ADDED demand (it stays for waves after the defender that made it), never a contradiction of an entry (review 90 round 2, Medium)
TARGET_FLAGS = ('--clear-all', '--first-wave-no', '--first-wave-have', '--first-combos', '--first-runes', '--first-attr-combos')


def contradicts(e, icon_flags):
    """The flags of an icon reading that a NAMED entry does not have: the entry says what the move must do, and an icon flag of another kind of demand (毛倡妓: the icon
    adds --clear-all=l, the entry says --first-wave-no=l) would plan the opposite. [] when the entry has no flags (it says nothing about the target) or they agree. Review 90 round 1 (M)."""
    names = {f.partition('=')[0] for f in e['move']['flags']}
    if not names:
        return []
    return [f for f in icon_flags if f.partition('=')[0] in TARGET_FLAGS and f.partition('=')[0] not in names]


def stops(e):
    """True when the entry of a NAMED defender stops a tool before the move (the route stop or hand)."""
    return bool(e and e['move']['route'] in ('stop', 'hand'))


def ignore_of(e, key):
    return next((ig for ig in e['ignores'] if ig['profile_key'] == key), None)


def say(text):
    sys.stdout.reconfigure(encoding='utf-8')
    print(text)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    p.add_argument('command', nargs='?', choices=['list', 'show', 'icon'])
    p.add_argument('argument', nargs='?')
    p.add_argument('files', nargs='*', type=Path)
    p.add_argument('--schema', action='store_true', help='print the JSON Schema')
    a = p.parse_args(argv)
    sys.stdout.reconfigure(encoding='utf-8')
    if a.schema:
        print(json.dumps(dict(SCHEMA, **{'$schema': 'https://json-schema.org/draft/2020-12/schema'}), ensure_ascii=False, indent=1))
        return 0
    if a.command is None:
        paths = ([Path(a.argument)] if a.argument else []) + a.files or [PATH]
        bad = 0
        for path in paths:
            try:
                d = load(path)
                print(f'OK {path.name}: {len(d["entries"])} entries')
            except (ValueError, OSError) as error:
                print(f'INVALID {path}: {error}')
                bad += 1
        return 1 if bad else 0
    data = load()
    if a.command == 'list':
        for e in data['entries']:
            print(f'{e["key"]:22} {e["kind"]:8} route={e["move"]["route"]:9} {e["move"]["status"]:12} {" | ".join(e["names"][:3])}')
        return 0
    if not a.argument:
        p.error(f'{a.command} needs an argument')
    if a.command == 'show':
        try:
            e = lookup(a.argument, data)
        except ListError as error:
            print(error)
            return 2
        if e is None:
            print(f'no entry named {a.argument!r}; {READ}')
            return 2
        print('\n'.join(lines(e)))
        return 0
    found = by_icon(a.argument, data)
    print('\n'.join(l for e in found for l in lines(e, short=True)) if found else read_text(f'no entry of the list is found by the icon {a.argument}'))
    return 0 if found else 2


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (ValueError, OSError) as error:
        print(error, file=sys.stderr)
        sys.exit(2)
