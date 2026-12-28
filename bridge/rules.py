"""Work order 120: the solver flags that the app may send, and the reading of the enemy HP bars as sub-waves. Work order 138: the enemy icon against the rules of a wave, the choices that
an answer offers, and the reasons after which the word of the user about the icon still counts. Work order 154: which of these reasons are no sign for the rules of a wave (NO_SIGN); the
class of each flag and the choices of the app are in options.py."""
import fnmatch
import re
from types import SimpleNamespace
import seam  # noqa: F401  (the import path of the tools)
import bar_ends
import defender
import defender_list
import enemy
import wave_change

CELL = r'[0-5],[0-4]'
TARGET = r'(0?[1-9]|[1-9][0-9])[+]?'
LETTERS = r'[wfgldh](,[wfgldh])*'
_LETTER = {'water': 'w', 'fire': 'f', 'wood': 'g', 'light': 'l', 'dark': 'd', 'heart': 'h'}
COLOUR = r'(water|fire|wood|light|dark|heart)'
TYPES = rf'({LETTERS}|{COLOUR}(,{COLOUR})*)'
# The options of spin.sh with its patterns (test_bridge.py compares the two). Not here: --dry and --no-final (the bridge is always dry), --team, --arena,
# --defender and --use-team-ignores (fields of the session), --shocked-series (it names files; a series over HTTP is not built).
FLAGS = {
    '--first-combos': rf'({TARGET}|max)', '--first-attr-combos': TARGET, '--first-runes': rf'{TARGET}|(0?[1-9]|[1-9][0-9]),more', '--total-combos': r'(0?[1-9]|[1-9][0-9])[+]|max',
    '--combo-policy': r'(auto|off)', '--2-match': rf'{TYPES}(,(first|later))?(,turn)?', '--2-match-when': r'(all|first|later)', '--convert': r'start:[1-9][0-9]?(,turn)?', '--keep': rf'{TYPES}(,first)?', '--first-wave-no': TYPES, '--first-wave-have': TYPES, '--first-wave-have-enhanced': TYPES, '--clear-all': rf'{TYPES}(,most)?', '--prefer': TYPES,
    '--shield-rule': r'(clear_all|keep_one|keep:[1-9]|clear_none)', '--stop-rows': r'[0-4](,[0-4]){0,4}', '--stop-cell': rf'{CELL}(\+{CELL}){{0,29}}',
    '--enhanced-cell': rf'{CELL}(\+{CELL}){{0,29}}', '--no-end-cell': rf'{CELL}(\+{CELL}){{0,29}}', '--dissolve-later': rf'{CELL}(\+{CELL}){{0,5}}',
    '--start': CELL, '--end': CELL, '--beam': r'[0-9]{2,4}', '--move-time-ms': r'[1-9][0-9]{3,4}', '--max-path': r'[0-9]{1,2}',
    '--max-moves': r'([1-9]|[1-9][0-9]|1[0-2][0-9])', '--shock-bases': LETTERS, '--l-groups': r'[1-3](,[wfgldh])?', '--shape-groups': r'[LT+],[1-3](,[wfgldh])?', '--squares': r'[34],[wfgldha]',
    '--colour-runes': r'[wfgldh],([1-9]|[12][0-9]|30)',
    '--type-runes': r'[wfgldh],([1-9]|[12][0-9]|30)', '--equal-groups': r'[wfgldh](,[wfgldh]){1,5}', '--most-combos': r'([1-9]|1[0-9]|20)',   # work order 179 (issue #183): three shields of the game
    '--overlay': r'grid'}   # work order 164: the enemy text names 結界地型, so only the first batch clears (spin_one.take_overlay; no option of the solver)
# (Work order 168: `--2-match` can end with `first` or `later` here, and spin.sh does not take that: the panel has the two as keys of the row of the colours, and a row has ONE value. `check_flags`
# keeps this one form, `typed` makes the two options of spin.sh of it.
# Work order 170: `--keep` can end with `first` in the same way. The row `Never clear` keeps its colours in the whole move, and with the key `1st only` in the first batch only: that is `--first-wave-no` of
# spin.sh. A call of before can still send `--first-wave-no`: it comes back as it was sent, because the app compares the flags of an answer with the ones that it sent. What the service itself OFFERS as flags
# has the form of the row: `offer`. And `--clear-all` can end with `most`: the row `Clear a colour` clears ALL runes of its colours in the first batch, and with the key `most` as many of them as possible in
# the whole move: that is the wish `--prefer` of spin.sh.
# Work order 177 (issue #181): one type that never clears AND another one that only does not clear in the first batch, together in the panel. So `--first-wave-no` has a row of its own for an app with the room, and
# `Never clear` has no key `1st only` there. The FORM of a rule then depends on the list of the app: OWN in the functions below names the options of KEYS that have a row of their own there (options.own_rows).)
# Work order 177 (issue #180): `--shape-groups` is a row with the shape, the number and the type (`T,2,w`), for an app whose panel scrolls. Its L is `--l-groups` of spin.sh, the proven kind (`typed`), and spin.sh does not
# take an L there. So a wave with L shapes has two forms, the row of each kind of app (`form`): `--l-groups=2` for each app of before, `--shape-groups=L,2` for the new one.
# Work order 179: `--first-runes` is a row with a number and the key `or more` (`13,more`), and spin.sh has a `+` there (`13+`): `typed` makes the one of the other, `form` the other way round.
KEYS = {'--first-wave-no': ('--keep', 'first'), '--prefer': ('--clear-all', 'most')}   # an option of spin.sh -> the row and the key of it that say the same
ONE_BOARD = ('--stop-cell', '--enhanced-cell', '--no-end-cell', '--dissolve-later', '--start', '--end')   # they name cells: true for one board only
L_SHAPES, SHAPES, RUNES, MORE = '--l-groups', '--shape-groups', '--first-runes', ',more'
MECHANIC = (L_SHAPES, SHAPES, '--squares', '--colour-runes')
PINS = ('--first-combos', '--first-attr-combos', '--first-runes', '--total-combos', '--beam', '--max-path', *MECHANIC)
WITH_MECHANIC = ('--move-time-ms', '--max-moves', '--shield-rule', '--overlay')
SESSION = ('--team', '--arena', '--defender', '--use-team-ignores')   # options of spin.sh that are fields of a session here
ALWAYS = ('--dry', '--no-final', '--team-incomplete-ok')                  # options of spin.sh that the service decides itself (it is always dry; it takes a complete team profile only)
# Work order 127 round 2: the options of spin.sh that open a kind of board and that the app cannot set. A stop of the tools tells the operator to run them ("run again with --sticky"); the
# text for the app never does (app_text). Every option of spin.sh is in FLAGS, SESSION, ALWAYS or here (test_first_live.py compares them).
NOT_HERE = ('--sticky', '--shocked-series', '--one-touch')


# Work order 138, point 5: `icon_read` is the word of the user about ONE enemy in ONE phase (each HP bar is a phase). It is the word of ONE wave step (review 138, H1: a step that does not say it
# has no word, as before this order), and between two steps the service drops it at every refusal and at every stop of auto-wave, except the refusals of this list: they say nothing about the
# enemy, the wave or the game (the picture, its age and its way to the PC; the plan and its ticket; a search that ran out of time; no other path; a read that was not recorded). It is the list of
# the app of work order 132 (`KEPT` in Turns.kt) for the codes that the service gives. This list only takes the word away earlier than the next step does; it never keeps a word.
KEEPS_WORD = ('capture_too_old', 'old_frame', 'no_stamp', 'bad_frame', 'base_gone', 'format_refused', 'ticket', 'busy', 'plan_expired', 'plan_gone', 'frame_gone', 'solver_timeout', 'no_alternative',
              'read_not_recorded')
# Work order 154: every refusal that takes the word about the icon away (every code that is not in KEEPS_WORD) is also a sign that the rules of the wave are to check (core._doubt), except these:
#   enemy_rule                       a question of the service about the enemy icon, which the user answers with a new word or with flags. With it as a sign, a wave with rules and an icon that
#                                    the PC cannot name could never be played by auto-wave: the question would open the rules, and the look at the rules takes the word away
#   read_defender                    the same question in the arena: the tools want a read of the defender, and no plan comes before a read step is recorded on a frame. It comes on the
#                                    first wave of each battle too: as a sign, a session that starts with its rules (the way of spin.sh) would wait at its first plan after the read
#   auto_stopped, rules_check        the echo of a stop that was a sign, or was none, when it came
#   rules_refused, options_changed   a `session/rules` that is refused for what the REQUEST holds says nothing about the enemy. (They are not in KEEPS_WORD: that list is the list `KEPT` of the
#                                    app, and an app drops its word at a code that its list does not have; the service must not keep a word that the app took for gone)
NO_SIGN = ('enemy_rule', 'read_defender', 'auto_stopped', 'rules_check', 'rules_refused', 'options_changed')
# Work order 138, point 3: the decisions of a wave for shielded runes that FLAGS permits, in the order of special_cells.SHIELD_RULES, each with its words for the phone. `keep:1` is `keep_one`.
SHIELD_RULES = (('clear_all', 'Clear every shielded rune in the first batch.'), ('keep_one', 'Keep at least one shielded rune on the board.'),
                *((f'keep:{n}', f'Keep at least {n} shielded runes on the board.') for n in range(2, 10)), ('clear_none', 'Clear no shielded rune.'))


def pc_only(text):
    """The options of NOT_HERE that TEXT names."""
    return [o for o in NOT_HERE if re.search(rf'(?<![\w-]){o}(?![\w-])', text)]


def app_text(text, code, phone):
    """Work order 127 round 2 (review 127, Medium 2): TEXT of a tool as the app may show it. A sentence that tells the user to run an option of spin.sh that the app cannot set (NOT_HERE:
    `--sticky`, `--shocked-series`) is cut, and PHONE, the short text of the refusal CODE, says what the user can do. When the first sentence (it names the stop) is such a sentence, only CODE
    stays of the text. A text without such an option is not changed (it can still name a command of the PC: it is for the log, PROTOCOL.md)."""
    if not pc_only(text):
        return text
    parts = re.split(r'(?<=\.)\s+', text)
    kept = code if pc_only(parts[0]) else ' '.join(part for part in parts if not pc_only(part))
    return f'{kept}{"" if kept.endswith(".") else "."} In the app: {phone}'


def one_turn(value):
    """(VALUE without its last key `turn`, True when it was there) of a value of `--2-match`: `w,h,first,turn` counts for one played move, `w,h,first` for the battle or the wave (work order 171, twos.py)."""
    rest, _, last = value.rpartition(',')
    return (rest, True) if last == 'turn' else (value, False)


def twos(value):
    """(the colours, the key behind them) of a value of `--2-match`, `--keep` or `--clear-all`: `w,h,first` is ('w,h', 'first'), `w,h,most` is ('w,h', 'most'), `w,h` is ('w,h', 'all'). The key `turn` says
    nothing about the batches: `one_turn`."""
    value = one_turn(value)[0]
    colours, _, last = value.rpartition(',')
    return (colours, last) if last in ('first', 'later', 'most') else (value, 'all')


def members(value):
    """The colours of a value of TYPES as letters, as they were written: `fire,wood` is ['f', 'g']."""
    return [_LETTER.get(part, part) for part in value.split(',')]


def _together(*values):
    """The colours of VALUES as one value: letters, each one time, in the order of the first."""
    return ','.join(dict.fromkeys(letter for value in values if value for letter in members(value)))


def typed(flags):
    """FLAGS (as `check_flags` gives them) as options of spin.sh: `--2-match=w,h,first` is `--2-match=w,h` and `--2-match-when=first` there, and `--keep=f,first` is `--first-wave-no=f` (work order 170; with
    a `--first-wave-no` beside it: the colours of both). `--clear-all=w,f,most` is `--prefer=w,f`. ALL SIX colours that stay out of the first batch are `--keep`: without a first batch no batch comes after it, so
    no rune clears in the whole move, and the solver says that at once. Work order 177: also when the two rows name the six TOGETHER (two that never clear, and the other four not in the first batch). An L of the
    row of the shapes is `--l-groups`: `--shape-groups=L,2,w` is `--l-groups=2,w`. Work order 179: `--first-runes=13,more` is `--first-runes=13+`."""
    out = {}
    for name, value in flags.items():
        name, value = _own_form(name, value, ())
        colours, when = twos(value) if name in ('--2-match', '--keep', '--clear-all') else (one_turn(value)[0], 'all')   # (work order 173: `--convert=start:5,turn` is `--convert=start:5`)
        name = next((option for option, key in KEYS.items() if key == (name, when)), name)
        out[name] = _together(out[name], colours) if name in KEYS and name in out else colours
        if name == '--2-match' and when != 'all':
            out['--2-match-when'] = when
    if '--first-wave-no' in out and len(set(members(six := _together(out.get('--keep'), out['--first-wave-no'])))) == 6:
        out = {name: value for name, value in dict(out, **{'--keep': six}).items() if name != '--first-wave-no'}
    return out


def demands(flags):
    """FLAGS as options of spin.sh, for a question about what they promise: a colour that clears in NO batch (`--keep`) does not clear in the first one either (`--first-wave-no`)."""
    out = typed(flags)
    if '--keep' in out:
        out['--first-wave-no'] = _together(out['--keep'], out.get('--first-wave-no'))
    return out


def form(flags, own=()):
    """The rules FLAGS of a wave in the form of the rows of a panel: what a call of before says with a key that this panel does not have, or with an option that is a key there (KEYS). `--keep=d,first` is
    `--first-wave-no=d` for a panel with that row (OWN), beside the colours that it has already. For each other panel `--first-wave-no=d` is `--keep=d,first`, but only while the row is free: a row has ONE value,
    and no demand is lost. The colours of a changed rule are letters in the order of the list. L shapes and a number of runes have the name and the value of the row of this panel (`_own_form`)."""
    out = dict(_own_form(name, value, own) for name, value in flags.items())
    ordered = lambda value: ','.join(letter for letter in _LETTER.values() if letter in members(value))   # noqa: E731
    for option, (row, key) in KEYS.items():
        colours, said = twos(out.get(row, ''))
        if option in own and said == key:
            del out[row]
            out[option] = ordered(_together(out.get(option), colours))
        elif option not in own and option in out and row not in out:
            out[row] = f'{ordered(out.pop(option))},{key}'
    return out


def _own_form(name, value, own):
    """(NAME, VALUE) of a rule, and for L shapes the ones of the row of a panel: `--shape-groups=L,2` with the row of the shapes (OWN), `--l-groups=2` without it. `--first-runes=13,more` with the row of the number of
    runes, `--first-runes=13+` without it, as for spin.sh (work order 179)."""
    if name == RUNES:
        number = value.removesuffix('+').removesuffix(MORE)
        return name, number if number == value else number + (MORE if RUNES in own else '+')
    if SHAPES in own and name == L_SHAPES:
        return SHAPES, f'L,{value}'
    if SHAPES not in own and name == SHAPES and value.startswith('L,'):
        return L_SHAPES, value[2:]
    return name, value


def offer(flags, merged=None, own=()):
    """FLAGS ({name: text}) as the service offers them to a client: the form of the rows of its panel (`--first-wave-no=d` is `--keep=d,first` there, `--prefer=w` is `--clear-all=w,most`; OWN: the options that have a
    row of their own in it), so that the panel can show a rule that the client took over. A row has ONE value: when FLAGS have the option of the row too, the other one keeps its own name, and no demand is lost.
    MERGED: the flags of the wave to which the client can add FLAGS, as the client has them. The app adds a rule only while the wave has no other value for its option (issue #161, L4: the owner who keeps Fire,
    `--keep=f`, had no key for the crest of Dark, `--keep=d,first`). So of the two names of a rule it gets the one of its panel, and the other one when that is taken: the service takes both, and it gives the
    rules back in the form of the panel (`form`)."""
    have, out = merged or {}, {}
    for name, value in (_own_form(name, value, own) for name, value in flags.items()):
        row, key = KEYS.get(name, (None, None))
        free = row is not None and row not in flags and have.get(row) in (None, f'{value},{key}')
        if free and (name not in own or have.get(name) not in (None, value)):
            out[row] = f'{value},{key}'
        else:
            out[name] = value
    return out


def check_flags(flags):
    """FLAGS ({name: text}), or a ValueError: the rules of spin.sh. They stay as they are, but for one thing: `--2-match-when` goes into the value of `--2-match` (work order 168), the form of the panel."""
    if not isinstance(flags, dict):
        raise ValueError('flags: an object of flag names and texts')
    for name, value in flags.items():
        if name not in FLAGS:
            raise ValueError(f'flags: {str(name)[:40]!r} is not a flag that the app can set')
        if not isinstance(value, str) or not re.fullmatch(FLAGS[name], value, re.A):
            raise ValueError(f'flags: the value of {name} is not valid')
    if '--first-runes' in flags and {'--first-combos', '--first-attr-combos'} & set(flags):
        raise ValueError('flags: --first-runes cannot go with --first-combos or --first-attr-combos')
    alone = [f for f in flags if f in MECHANIC]
    if alone and set(flags) - {alone[0], *WITH_MECHANIC}:
        raise ValueError(f'flags: {alone[0]} is solved alone')
    out = dict(flags)
    when = out.pop('--2-match-when', None)
    if when is not None:
        if '--2-match' not in out:
            raise ValueError('flags: --2-match-when needs --2-match, the colours')
        if twos(out['--2-match'])[1] != 'all':
            raise ValueError('flags: --2-match names its batches already, and --2-match-when names them again')
        if when != 'all':
            colours, turn = one_turn(out['--2-match'])
            out['--2-match'] = f'{colours},{when}' + ',turn' * turn
    return out


def bars(frame, arena=False):
    """The enemy HP bars of FRAME, left to right: [dict(x0, x1, text, upper, lower, limits)]; upper is None without a second bar; '?' is a bar that cannot be read. Every bar of every enemy, as the wave
    answer of the service sees them (bar_ends.seen: the reading of the tools, and in a stage the two ends of a bar that an effect hides). LIMITS (work order 167): how far the fill of the active bar goes at
    least and at most, or None; the text of an active bar without a number shows them (`58-66%`)."""
    out = []
    for x0, x1, lower, upper, limits in bar_ends.seen(frame, arena):
        text = wave_change.show_bar(enemy.active(lower, upper), limits, x1 - x0)
        out.append(dict(x0=x0, x1=x1, text=text if upper is None else f'{text}+{wave_change.show_bar(lower, None, 0)}', upper=upper, lower=lower, limits=limits))
    return out


def hp_text(found):
    """The bars of `bars` as enemy.hp_text writes them: `100%,40%`, an enemy with two bars `ACTIVE+NEXT`; None without a bar."""
    return ','.join(b['text'] for b in found) or None


def stack(found):
    """The bars of `bars` as wave_change reads them: [(x0, x1, lower, upper)]."""
    return [(b['x0'], b['x1'], b['lower'], b['upper']) for b in found]


def readable(found):
    return wave_change.readable(stack(found))


def known(found):
    """True when there is a bar and each active bar of `bars` has a number, or limits that say that it is surely below full (work order 167). That is enough for a plan of auto-wave: the answer after the
    move says if the bar is lower, or that nobody can say it. Another capture can still help a bar that may be full."""
    return bool(found) and all('?' not in (b['lower'], b['upper']) or (b['limits'] is not None and b['limits'][1] < b['x1'] - b['x0']) for b in found)


def sub_wave(before, after, moved=True):
    """('same' | 'ended' | 'unknown', reason). Each HP bar is a sub-wave: `same` only when every bar of BEFORE is still there and did not rise. The rule is wave_change.sub_wave, the ONE
    rule of the tools and the service (work order 126): the wave signal of the tools gives the same answer for the same two frames (`Verdict.sub_wave`).

    A bar that was full and is full after a move (MOVED) is `unknown`: no damage, or a bar that ended in one move with a full one behind it look the same."""
    return wave_change.sub_wave(stack(before), stack(after), moved)


# ---- the enemy icon and the rules of a wave (work order 138) -----------------------------------------------------------------------
def empty(found):
    """True when an active HP bar of `bars` reads 0 and still stands at its place: the enemy has a rest of HP below one percent."""
    return any(enemy.active(b['lower'], b['upper']) == 0 for b in found)


def _solver_flags(reading):
    """The solver flags of an icon reading of defender.py as an object."""
    return {name: value for name, _, value in (flag.partition('=') for flag in reading.flags)}


def icon_flags(reading, merged=None, own=()):
    """The rule of an icon reading of defender.py as the service offers it for a wave with the flags MERGED (`offer`): the form of every `flags` of the protocol."""
    return offer(_solver_flags(reading), merged, own)


def covers(merged, flags):
    """True when the flags MERGED of a wave ({name: text}) hold every demand of FLAGS (['--name=value']) by the merge rule of the tools (defender.merge_flags): the colours of the wave contain the
    colours of the demand, its combo floor is not lower. The order of colours says nothing."""
    listed = [f'{k}={v}' for k, v in demands(merged).items()]
    plain = lambda some: {(k, frozenset(v.split(','))) for k, _, v in (f.partition('=') for f in some)}   # noqa: E731
    try:
        return plain(defender.merge_flags(listed, SimpleNamespace(flags=tuple(flags)))) == plain(listed)
    except defender.Conflict:
        return False


def entry_of(name):
    """The entry of the defender list that the user NAMED in a read step, or None: no name, or `unlisted` (the user read the text and the list has no entry for it: that names nothing)."""
    if not name or defender_list.normal(name) == defender_list.UNLISTED:
        return None
    return defender_list.lookup(name)


def _entry_flags(entry, reading, own=()):
    """(flags, needs) of an entry of the defender list, for a choice: FLAGS {name: text} are its demands that the app can send as they are, a placeholder of the entry (`--clear-all=X`,
    `--total-combos=N+`) filled with the value that the icon READING gives for the same option. NEEDS [name]: the options that are left: a placeholder without a value from the icon, an option that
    names cells of one board, an option that the app cannot set (`--sticky`)."""
    flags, needs, icon = {}, [], _solver_flags(reading)
    for flag in entry['move']['flags']:
        name, _, value = flag.partition('=')
        if name in FLAGS and name not in ONE_BOARD and re.fullmatch(FLAGS[name], value, re.A):
            flags[name] = value
        elif name in FLAGS and name not in ONE_BOARD and name in icon and re.fullmatch(FLAGS[name], icon[name], re.A):
            flags[name] = icon[name]
        else:
            needs.append(next(iter(offer({name: ''}, own=own))))
    return offer(flags, own=own), needs


def entry_lacks(entry, reading, merged):
    """What the flags MERGED of a wave lack for the NAMED entry of the defender list, as flag texts; [] when the wave has all of it. Stricter than spin.sh (it takes a name with any flags), and as
    turn.py reads a named defender: the demands of the entry count, and the demands of the icon that the entry does not contradict count too (a combo floor of a side mark is an added demand).
      * a demand of the entry with a value (`--first-wave-no=d`): the wave must hold it (covers);
      * a demand with a placeholder (`--clear-all=X`): the wave must have the option, with any value (the user read the value in the text). Issue #161, L6: the option itself (`typed`), not a rule that also holds
        it (`demands`): a colour that the owner keeps in the whole move for his team says nothing about the text of the enemy;
      * an option that names cells of one board, or that the app cannot set: not asked here (the tools read the marks of the board, or refuse the name: `defender_list`);
      * a flag of the icon that the entry contradicts (defender_list.contradicts: the entry of the NAME decides): not asked, but only when the entry is about the icon in the SLOT (_slot).
        Review 138, L2: an entry that is about another icon waives no demand of this one (`tsukuyomi` with `--first-wave-no=d` against the icon `five_colour`: the five colours are still
        asked), and an entry that fits only a mark beside the slot does not either (`combo-side-mark` against `clear_all:w+combo_floor:6@side`: Water is still asked)."""
    lacking, have = [], typed(merged)
    for flag in entry['move']['flags']:
        name, _, value = flag.partition('=')
        if name not in FLAGS or name in ONE_BOARD:
            continue
        valued = bool(re.fullmatch(FLAGS[name], value, re.A))
        if (valued and not covers(merged, [flag])) or (not valued and name not in have):
            lacking.append(flag)
    against = set(defender_list.contradicts(entry, reading.flags)) if _slot(entry, reading) else set()
    return lacking + [flag for flag in reading.flags if flag not in against and not covers(merged, [flag])]


def _fits(entry, reading):
    """True when an icon pattern of the ENTRY of the defender list fits the label of READING or a part of it (defender_list.by_icon has this rule for the entries of the kind `rule`)."""
    return any(fnmatch.fnmatchcase(part, pattern) for pattern in entry['icons'] for part in defender_list.parts(reading.label))


def _slot(entry, reading):
    """True when the ENTRY is about the icon in the slot of READING: one of its icon patterns fits the label or a part of it (as _fits), and the first part of that pattern (not a bare `*`)
    fits the first part of the label, which is the icon in the slot (`kind[:detail]`; what follows a `+` is a mark beside it). `clear_all:*` is about the slot of
    `clear_all:w+combo_floor:6@side`; `*+combo_floor:*@side` fits that label by its side mark only."""
    first = reading.label.split('+')[0]
    return any(pattern.split('+')[0] != '*' and fnmatch.fnmatchcase(first, pattern.split('+')[0]) and any(fnmatch.fnmatchcase(part, pattern) for part in defender_list.parts(reading.label))
               for pattern in entry['icons'])


def _names_stop(entry, reading):
    """True when the ENTRY is about the kind of READING for which the tools stop: one of its icon patterns fits the label and names that kind. The entry of the combo side mark fits
    `time_cut+combo_floor:6@side` by its pattern `*+combo_floor:*@side`, and it says nothing about the hourglass: it does not open that stop."""
    return any(re.search(rf'(?<![a-z_]){re.escape(reading.kind)}(?![a-z_])', pattern) and any(fnmatch.fnmatchcase(part, pattern) for part in defender_list.parts(reading.label)) for pattern in entry['icons'])


def icon_question(reading, merged, word, name, offered=None):
    """What the service must still hear about the enemy icon READING (defender.py) of a wave with the flags MERGED: (code, text for the log), or (None, '') when nothing is open.
    WORD: the label for which the user said `icon_read` (no rule beside the flags), or None. NAME: the defender of a read step that was RECORDED for this wave (a frame of the settled battle
    screen: core._read), or None: a name without such a read is only a name and opens nothing. OFFERED: the rule of the icon for the words, as this client gets it (`icon_flags`; else for a client without a list).

      icon_unnamed    the PC cannot name the icon (kind `unknown`). The word of the user for THIS label answers it, or a recorded read (also `unlisted`: the user read the text).
      icon_uncovered  the icon has a rule and the flags of the wave do not hold it. Only the flags answer it. With a named entry: the wave lacks a demand of the entry or of the icon (entry_lacks).
      icon_stops      the PC names an icon for which the tools always stop (defender.KINDS_STOP: a shape, a time cut, sticky, shock ...). No flag and no word opens it; only a recorded read
                      that names an entry of the defender list about this kind of icon does (_names_stop), with the demands of that entry in the flags.

    `unlisted` names no entry (work order 138, point 1; review 132, new issue 1): after it the service keeps its own reading of an icon that it can name. Before, any name opened every icon.
    The texts of the three codes begin with the sentence that the app of work order 132 reads (`the enemy icon reads ... do not cover it`); the text about a named entry has other words."""
    entry = entry_of(name)
    offered = icon_flags(reading, merged) if offered is None else offered
    said = f'the enemy icon reads `{reading.label}`' + (f' (its rule: {" ".join(f"{name}={value}" for name, value in offered.items())})' if reading.flags else '')   # (the app takes the rule out of these words and sends it: in the form of the panel, work order 170)
    if reading.kind == 'unknown' and entry is None:
        if name is not None or (word is not None and word == reading.label):
            return None, ''
        return 'icon_unnamed', said + f' and the flags of this wave do not cover it: read the enemy text and set the flags, or say icon_read "{reading.label}" in a wave step'
    if entry is not None:
        if reading.stop and reading.kind != 'unknown' and not _names_stop(entry, reading):
            return 'icon_stops', f'the defender `{entry["key"]}` of the list was named, and {said}: the PC always stops for this kind of icon, and the entry is not about it'
        lacking = entry_lacks(entry, reading, merged)
        if lacking:
            return 'icon_uncovered', f'the defender `{entry["key"]}` of the list was named, {said}, and the flags of this wave do not have {" ".join(lacking)}: set the flags'
        return None, ''
    if not reading.stop and covers(merged, reading.flags):
        return None, ''
    if reading.stop:
        return 'icon_stops', said + (' and the flags of this wave do not cover it: the PC always stops for this kind of icon and no flag opens it. Auto-wave does not play this wave; in preview, read the enemy text '
                                     'and look at each path')
    return 'icon_uncovered', said + ' and the flags of this wave do not cover it: read the enemy text and set the flags'


def defender_choices(reading, own=()):
    """Work order 138, point 3: the entries of the defender list that fit the icon READING, as what a client can send with `session/wave` (OWN: as in `offer`): [dict(defender, names, flags, needs, route)].
    DEFENDER is the key of the entry (the name of the read step), FLAGS its rule as flags that the app can send (_entry_flags), NEEDS the options that the user must still set, ROUTE the route of
    the entry (`stop` and `hand`: the tools refuse a plan under this name). An entry fits when one of its icon patterns fits the label or a part of it and its flags do not contradict the flags of the
    icon (defender_list.contradicts). `unlisted` is always possible and is not in the list. Nothing here is a new way in: the service checks the name and the flags as before."""
    out = []
    for entry in defender_list.current()['entries']:
        if _fits(entry, reading) and not defender_list.contradicts(entry, reading.flags):
            flags, needs = _entry_flags(entry, reading, own)
            out.append(dict(defender=entry['key'], names=list(entry['names']), flags=flags, needs=needs, route=entry['move']['route']))
    return out


def shield_choices(shielded=None):
    """Work order 138, point 3: the shield rules that FLAGS permits, as what a client can send with `session/wave`: [dict(flags, phone)]. SHIELDED: how many shielded runes the refusal names;
    `keep:N` is offered only below that number (N runes of N kept is `clear_none`)."""
    most = 10 if not shielded else shielded
    return [dict(flags={'--shield-rule': value}, phone=text) for value, text in SHIELD_RULES if not value.startswith('keep:') or int(value[5:]) < most]
