"""The arena defender list (work order 90): one tracked file, `plans/arena/defenders.json`, that says per defender or rule what the move must do. No device imports.

  defender_list.py [FILE ...]        validate the list (no path = plans/arena/defenders.json); --schema prints its JSON Schema
  defender_list.py list              the keys, the names and the route of every entry
  defender_list.py show NAME         one entry as the operator instruction (NAME = a key or any name of the entry, spaces and dots ignored)
  defender_list.py icon LABEL        the entries that an icon label of defender.py (`puzzle`, `clear_all:l`, `puzzle+combo_floor:6@side`) points to
  defender_list.py dialog IMAGE      read a saved long-press dialog (1080x2340 capture) with the OCR and name the entry (work order 114, issue #21); no device, no input

`status.py`, `turn.py` and `spin.sh` print the entry of the defender they recognise as the next instruction (`--defender NAME` names it; an icon points to
the rule entries). A defender that the list cannot name prints READ_DEFENDER: long-press the enemy, read the text, name it with --defender NAME or say
`--defender unlisted` (the read text then belongs in this list). The list never adds a flag to a move; only an entry with the route `stop` or `hand` stops a tool, and an entry that lists an
option of the tools (`--sticky`: work order 127 round 2) stops it until the operator types that option for the wave.
Unknown or unproven facts carry the status `text only` or `unproven` (never written as proven).
"""
import argparse
import fnmatch
import json
import re
import sys
import unicodedata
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
# Work order 127 round 2 (review 127, Medium 1): options of spin.sh and turn.py that are no solver flag and that only the operator can give (the list never adds a flag). An entry that lists one
# is played by the tools ONLY when the operator typed that option for the move (`stops`): `--sticky` says that he read sticky positions in the enemy text of THIS wave.
TOOL_OPTIONS = ('--sticky',)

RULE_TEXT = obj(dict(text=LONG, source=TEXT, reading=READING))
MOVE = obj(dict(route=dict(type='string', enum=ROUTES), flags=arr(FLAG), status=STATUS, instruction=LONG, evidence=arr(LONG)))
IGNORE = obj(dict(item=TEXT, profile_key={'type': ['string', 'null'], 'pattern': '^[a-z0-9][a-z0-9-]{0,39}$'}, status=IGNORE_STATUS, evidence=arr(LONG)))
HAND = obj(dict(case=LONG, why=LONG))
# Work order 114: how the long-press dialog text names the entry (read_dialog). `match`: alternatives; an alternative is a list of text pieces that must ALL be in the body of the dialog
# (after ocr.normalize, edit tolerance of ocr.contains); `not`: pieces that must NOT be in it; `max_chars`: the longest body (normalized) of a recorded dialog of this entry, times 1.35: a
# longer body holds a second rule that this entry does not explain (the dialog is then not named); `frames`: the recorded dialogs the rule was made from and checked against.
# Round 2 (review 114): `numbers`: the combo count that the body must state, for an entry whose flag has a FIXED number (`--total-combos=8+`: the text of the same skill with a 10 must not
# name it). Round 3: only a number directly before 連 or COM is a combo count, and no other combo count may be in the text (a lone 8 elsewhere in a 10-combo text named the entry before); `name_required`: the text is a skill that other defenders have too (the Dark conversion of 月讀 is the first-no-colour rule with a colour), so this entry is named only
# when the title names it AND the text fits (a text alone names the general rule entry).
DIALOG = obj({'match': arr(arr(TEXT, 1), 1), 'not': arr(TEXT), 'numbers': arr(string(r'[0-9]{1,5}')), 'name_required': dict(type='boolean'), 'max_chars': num(10, 400), 'frames': arr(LONG, 1)},
             ['match', 'max_chars', 'frames'])
ENTRY = obj(dict(key=KEY, kind=dict(type='string', enum=['defender', 'rule']), names=arr(TEXT, 1), rule_text=arr(RULE_TEXT, 1), icons=arr(TEXT), dialog=DIALOG,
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
            if flag in TOOL_OPTIONS:   # work order 127 round 2: the tool part of the route needs this option of the operator; without it the entry stops (the hand part)
                if move['route'] != 'tool+hand':
                    raise ListError(f'{e["key"]}: the option {flag} is typed by the operator for one wave: the route of such an entry is tool+hand (without the option the tools stop)')
                continue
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


def bad_characters(text):
    """Work order 118 (review 90): the code points in TEXT that no name has and that can forge a line of a log or hide text in it: control characters (line feed, escape, DEL, 0x80 to 0x9F), line and
    paragraph separators, direction and other format characters, surrogates."""
    return sorted({f'U+{ord(c):04X}' for c in text or '' if unicodedata.category(c) in ('Cc', 'Cf', 'Cs', 'Zl', 'Zp')})


def lookup(name, data=None):
    """The entry that NAME names (a key, or a name of the entry; spaces and dots ignored; a part of a name counts when it is two or more characters and names ONE entry).
    Returns the entry, or None. Raises ListError when the name fits several entries."""
    if bad_characters(name):
        raise ListError('the name of the defender holds control characters (' + ' '.join(bad_characters(name)) + '): type the name again')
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
    if bad_characters(name):   # also for `unlisted` (normal() drops a line feed): the name goes into logs
        raise ListError('--defender holds control characters (' + ' '.join(bad_characters(name)) + '): type the name again')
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
    """The flags of an icon reading that disagree with a NAMED entry: the entry says what the move must do, and an icon flag of another kind of demand (毛倡妓: the icon
    adds --clear-all=l, the entry says --first-wave-no=l) would plan the opposite. [] when the entry has no flags (it says nothing about the target) or they agree. Review 90 round 1 (M).
    Work order 118 (review 90 round 2): the same flag with ANOTHER VALUE is a clash too (月讀 says --first-wave-no=d, the icon reads --first-wave-no=l). A placeholder of the entry (X, N, N+) names no
    value and never clashes.
    Issue #110: an option of the tools (`--sticky`) is no demand of the move, so it clashes with no icon flag (see second_rule)."""
    said = {}
    for f in e['move']['flags']:
        if f in TOOL_OPTIONS:
            continue
        name, _, value = f.partition('=')
        said.setdefault(name, set()).add(value)
    if not said:
        return []
    out = []
    for f in icon_flags:
        name, _, value = f.partition('=')
        if name not in TARGET_FLAGS:
            continue
        if name not in said or not any(re.search(r'\b[XN]\b', v) or set(v.split(',')) == set(value.split(',')) for v in said[name]):
            out.append(f)
    return out


def second_rule(e, icon_flags):
    """Issue #110: the demands of an icon reading beside a NAMED entry that says only an option of the tools (`--sticky`): the rule of a second mark of that wave. The entry does not know this rule, so
    turn.py stops and says that it must be typed too. No such wave was recorded. [] for every other entry."""
    return [f for f in icon_flags if f.partition('=')[0] in TARGET_FLAGS] if needs(e) and set(e['move']['flags']) <= set(TOOL_OPTIONS) else []


def needs(e):
    """The options of the tools (TOOL_OPTIONS) that the entry lists: the tools play this defender only when the operator typed them."""
    return [f for f in e['move']['flags'] if f in TOOL_OPTIONS] if e else []


def stops(e, typed=()):
    """True when the entry of a NAMED defender stops a tool before the move: the route stop or hand, or (work order 127 round 2) an entry that lists an option of the tools (`--sticky`)
    that is not in TYPED, the options that the operator gave for this move. Without TYPED such an entry always stops (as the route hand did before)."""
    return bool(e and (e['move']['route'] in ('stop', 'hand') or set(needs(e)) - set(typed)))


def stop_text(e, typed=()):
    """The stop of spin.sh and turn.py for the entry E of a named defender (`plan_handoff:defender_list:KEY: ...`), or None when the entry does not stop (stops)."""
    if not stops(e, typed):
        return None
    missing = [f for f in needs(e) if f not in typed]
    how = f' and the tools play it only with {" ".join(missing)} (read the enemy text of THIS wave; run again with the option when it says so)' if missing and e['move']['route'] not in ('stop', 'hand') else ''
    return f'plan_handoff:defender_list:{e["key"]}: the route of this defender is `{e["move"]["route"]}`{how}: ' + '; '.join(h['why'] for h in e['hand_off'])


def ignore_of(e, key):
    return next((ig for ig in e['ignores'] if ig['profile_key'] == key), None)


# ---- the long-press dialog (work order 114, issue #21) ------------------------------------------------------------------------------------
# A long press on the defender opens a dark panel with the name (title), the attack and defence numbers, and the skill text. The reader below cuts the panel out of a 1080x2340 capture,
# reads it with the OCR (ocr.read_image; the OCR cache replays a recorded crop) and names the entry of the list by the TEXT (the `dialog` rule of an entry); the TITLE (a name of an entry)
# only AGREES with it (round 2, review 114: a name alone names nothing: one character has several cards with different skills, and the names are short). It reads only: the long press
# itself is an input (design review) and is not made here. A dialog that no entry explains is `unlisted` (never the nearest entry; a title that names an entry whose text does not fit is
# `unlisted` too); a title and a text that name different entries, or a text that is longer than the entry explains, are `ambiguous`; a picture that is no defender dialog is refused.
DIALOG_REGION = (110, 985, 970, 1700)   # x1, y1, x2, y2 of the 1080x2340 capture: the title, the stat row and the text, 12 lines (米基利's has 8; not the top bar, not the board)
TITLE_ROWS = 135                         # rows of the crop above this are the title (one or two lines) and the stat row; the skill text starts below (recorded: stat row at 98-104, text from 185)
PANEL_BAND = (155, 700, 40, 820)         # rows and columns of the crop where the panel is plain dark (text pixels are few)
PANEL_DARK = 0.65                        # share of dark pixels (brightness below 70) in that band: recorded dialogs 0.84 to 0.99, the same region of a battle frame 0.0 to 0.41
TITLE_INK = 300                          # bright coloured pixels (saturation over 90, brightness over 170) in the title rows: the title text (recorded dialogs 1,500 to 5,000)
NUMBER = re.compile(r'^\d{1,3}(,\d{3})+$')
COLOUR = {'火': 'f', '水': 'w', '木': 'g', '光': 'l', '暗': 'd', '心': 'h'}   # the OCR text is normalized to simplified Chinese: the same glyphs


class DialogReading:
    """What the dialog says. IS_DEFENDER: the picture is a defender dialog (dark panel, coloured title, and a stat row or a listed text). ENTRY: the entry that it names, else None.
    BASIS: `name` (the title), `text` (the rule text), `name+text`, `unlisted` (a defender dialog that no entry explains), `ambiguous`, `partial` (the text is longer than the entry explains),
    `refused` (no defender dialog). CANDIDATES: the keys that fit; ALSO: the rule entries that the text fits besides a named defender. TITLE and BODY: the OCR text. COLOURS and
    COUNTS: what the TEXT says (colour letters named before 屬性 / 符石 / 盾, the whole numbers of the body): the values for the X and N of a named rule entry; information, never a flag."""

    def __init__(self, is_defender, basis, title='', body='', entry=None, candidates=(), also=(), why='', numbers=False):
        self.is_defender, self.basis, self.title, self.body, self.entry = is_defender, basis, title, body, entry
        self.candidates, self.also, self.why, self.numbers = tuple(candidates), tuple(also), why, numbers
        text = _norm(body)
        self.colours = ''.join(dict.fromkeys(COLOUR[m] for m in re.findall(r'([火水木光暗心])(?:属性|符石|盾)', text)))
        self.counts = tuple(dict.fromkeys(re.findall(r'(?<!\d)\d+(?!\d)', text)))

    @property
    def key(self):
        return self.entry['key'] if self.entry else None

    def line(self):
        head = f'DEFENDER_DIALOG {self.key}' if self.entry else f'DEFENDER_DIALOG {self.basis}'
        extra = (f' also: {", ".join(self.also)}' if self.also else '') + (f' candidates: {", ".join(self.candidates)}' if self.candidates and not self.entry else '')
        return f'{head} (basis {self.basis}; title {self.title!r}){extra}' + (f' [{self.why}]' if self.why else '')

    def as_dict(self):
        return dict(is_defender=self.is_defender, basis=self.basis, key=self.key, title=self.title, candidates=list(self.candidates), also=list(self.also), why=self.why,
                    colours=self.colours, counts=list(self.counts))


def _panel_ok(crop):
    """(dark share of the panel band, ink pixels of the title rows) of a dialog crop."""
    import cv2
    r0, r1, c0, c1 = PANEL_BAND
    band = crop[r0:r1, c0:c1]
    dark = float((band.max(axis=2) < 70).mean()) if band.size else 0.0
    hsv = cv2.cvtColor(crop[:TITLE_ROWS], cv2.COLOR_BGR2HSV)
    ink = int(((hsv[..., 1] > 90) & (hsv[..., 2] > 170)).sum())
    return dark, ink


def _rows(boxes):
    """The boxes (text, x, y) in reading order: grouped into rows of boxes whose tops are within 22 px, each row left to right."""
    out, row = [], []
    for item in sorted(boxes, key=lambda b: (b[2], b[1])):
        if row and item[2] - row[0][2] > 22:
            out += sorted(row, key=lambda b: b[1])
            row = []
        row.append(item)
    return out + sorted(row, key=lambda b: b[1])


def _norm(text):
    import ocr
    return ocr.normalize(text)


EXACT_UP_TO = 6   # a piece of this many characters or fewer must be in the text exactly: the edit tolerance of ocr.contains (one error from five characters on) read 「同時消除水、」 as 「同時消除五」


def _found(haystack, piece):
    import ocr
    p = _norm(piece)
    return p in haystack if len(p) <= EXACT_UP_TO else ocr.contains(haystack, p)


def rule_matches(e, body):
    """True when the `dialog` rule of entry E fits BODY (normalized text)."""
    d = e.get('dialog')
    if not d:
        return False
    if any(_norm(n) in body for n in d.get('not', [])):
        return False
    if d.get('numbers') and set(re.findall(r'\d+(?=连|com)', body)) != set(d['numbers']):   # review 114 rounds 2 and 3: a fixed combo count comes from the TEXT (a 10 is not an 8, and 8 turns are no 8 combos)
        return False
    return any(all(_found(body, piece) for piece in alt) for alt in d['match'])


def name_in(e, title):
    """True when a name of entry E (two or more characters) is in TITLE (normalized, edit tolerance of ocr.contains)."""
    return any(len(_norm(n)) >= 2 and _found(title, n) for n in [*e['names']])


def name_dialog(title, body, numbers=False, structure=True, data=None):
    """The pure text step: TITLE and BODY are the OCR text of the dialog (raw), NUMBERS says that a stat row was read, STRUCTURE that the pixels show a dark panel with a coloured title.
    Returns a DialogReading. No OCR here: a test can pass the text of any recorded dialog."""
    data = data or current()
    t, b = _norm(title), _norm(body)
    if not structure:
        return DialogReading(False, 'refused', title, body, why='the picture shows no dark panel with a coloured title: not a defender dialog')
    named = [e for e in data['entries'] if name_in(e, t)]
    # a text that fits an entry names it; an entry with `name_required` (a skill that other defenders have too) counts only when the title names it as well
    texts = [e for e in data['entries'] if rule_matches(e, b) and (not (e.get('dialog') or {}).get('name_required') or e in named)]
    if not numbers and not texts and not named:
        return DialogReading(False, 'refused', title, body, why='no stat row and no entry that the title or the text names: not read as a defender dialog')
    both = [e for e in named if e in texts]    # round 2: a name needs the agreement of the text rule
    entry, basis, candidates, also = None, None, [], []
    if len(both) == 1:
        entry, basis = both[0], 'name+text'
        also = [e['key'] for e in texts if e is not entry]
    elif len(both) > 1:
        candidates = [e['key'] for e in both]
    elif texts and named:    # the title names one entry, the text another: not decided here
        candidates = sorted({e['key'] for e in named} | {e['key'] for e in texts})
    elif texts:
        if len(texts) == 1:
            entry, basis = texts[0], 'text'
        else:
            candidates = [e['key'] for e in texts]
    elif named:              # a title alone names nothing (one character has several cards with different skills)
        return DialogReading(True, 'unlisted', title, body, candidates=[e['key'] for e in named], numbers=numbers,
                             why='the title names ' + ', '.join(e['key'] for e in named) + ' but the text does not fit its rule: a name alone names nothing; read it, play it, name it with --defender NAME or --defender unlisted')
    if entry is None and candidates:
        return DialogReading(True, 'ambiguous', title, body, candidates=candidates, numbers=numbers,
                             why='the title and the text fit more than one entry (or different ones): the operator decides')
    if entry is None:
        return DialogReading(True, 'unlisted', title, body, numbers=numbers, why='no entry of the list explains this dialog: read it, play it, name it with --defender unlisted and add it to the list')
    limit = (entry.get('dialog') or {}).get('max_chars')
    if limit and len(b) > limit:
        return DialogReading(True, 'partial', title, body, candidates=[entry['key']], numbers=numbers,
                             why=f'the text has {len(b)} characters, the recorded text of {entry["key"]} at most {limit}: a second rule that the entry does not explain')
    return DialogReading(True, basis, title, body, entry=entry, also=also, numbers=numbers)


def read_panel(crop, data=None):
    """Read the dialog crop (the DIALOG_REGION of a capture: a BGR array of 860x715) with the OCR and name the entry. A crop of another size is refused."""
    import ocr
    w, h = DIALOG_REGION[2] - DIALOG_REGION[0], DIALOG_REGION[3] - DIALOG_REGION[1]
    if getattr(crop, 'shape', None) != (h, w, 3):
        return DialogReading(False, 'refused', why=f'the dialog crop must be {w}x{h} pixels (BGR)')
    dark, ink = _panel_ok(crop)
    structure = dark >= PANEL_DARK and ink >= TITLE_INK
    if not structure:   # no model call for a picture that has no panel
        return DialogReading(False, 'refused', why=f'no dark panel with a coloured title (dark {dark:.2f}, title ink {ink}): not a defender dialog')
    boxes = [(b['text'], min(p[0] for p in b['box']), min(p[1] for p in b['box'])) for b in ocr.read_image(crop)]
    head = _rows([b for b in boxes if b[2] < TITLE_ROWS and not NUMBER.match(b[0].strip())])
    numbers = any(b[2] < TITLE_ROWS and NUMBER.match(b[0].strip()) for b in boxes)
    body = _rows([b for b in boxes if b[2] >= TITLE_ROWS])
    return name_dialog(''.join(b[0] for b in head), ''.join(b[0] for b in body), numbers, True, data)


def read_dialog(frame, data=None):
    """Read the long-press dialog on a 1080x2340 capture (BGR array). Never raises for a picture that is not a dialog: the reading says `refused`."""
    if getattr(frame, 'shape', None) != (2340, 1080, 3):
        return DialogReading(False, 'refused', why='a 1080x2340 capture is needed')
    x1, y1, x2, y2 = DIALOG_REGION
    return read_panel(frame[y1:y2, x1:x2], data)


def say(text):
    sys.stdout.reconfigure(encoding='utf-8')
    print(text)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    p.add_argument('command', nargs='?', choices=['list', 'show', 'icon', 'dialog'])
    p.add_argument('argument', nargs='?')
    p.add_argument('files', nargs='*', type=Path)
    p.add_argument('--schema', action='store_true', help='print the JSON Schema')
    a = p.parse_args(argv)
    if hasattr(sys.stdout, 'reconfigure'):   # work order 114: a test redirects stdout to a StringIO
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
    if a.command == 'dialog':
        import cv2
        import numpy as np
        frame = cv2.imdecode(np.fromfile(a.argument, np.uint8), cv2.IMREAD_COLOR)
        if frame is None:
            print(f'cannot decode the image {a.argument!r}')
            return 2
        got = read_dialog(frame, data)
        print(got.line())
        says = f'  TEXT SAYS (ocr): colours {",".join(got.colours) or "none named"}; numbers {", ".join(got.counts) or "none"}: '
        if got.entry:
            print('\n'.join(lines(got.entry)))
            # round 2 (review 114, Low): the entry holds X and N as placeholders: what the text says is printed here (information, not a flag)
            print(says + 'use these for the X and N of the flags above')
        elif got.is_defender:
            print(f'  TEXT (ocr): {got.body}')
            print(says + 'no entry explains this text, so read ALL of it (it can hold two rules) before you choose a flag')   # round 3 (Low): the crossed swords dialogs are unlisted
        return 0 if got.entry else 2
    found = by_icon(a.argument, data)
    print('\n'.join(l for e in found for l in lines(e, short=True)) if found else read_text(f'no entry of the list is found by the icon {a.argument}'))
    return 0 if found else 2


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (ValueError, OSError) as error:
        print(error, file=sys.stderr)
        sys.exit(2)
