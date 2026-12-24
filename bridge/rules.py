"""Work order 120: the solver flags that the app may send, and the reading of the enemy HP bars as sub-waves."""
import re
import seam  # noqa: F401  (the import path of the tools)
import enemy

CELL = r'[0-5],[0-4]'
TARGET = r'(0?[1-9]|[1-9][0-9])[+]?'
LETTERS = r'[wfgldh](,[wfgldh])*'
COLOUR = r'(water|fire|wood|light|dark|heart)'
TYPES = rf'({LETTERS}|{COLOUR}(,{COLOUR})*)'
# The options of spin.sh with its patterns (test_bridge.py compares the two). Not here: --dry and --no-final (the bridge is always dry), --team, --arena,
# --defender and --use-team-ignores (fields of the session), --shocked-series (it names files; a series over HTTP is not built).
FLAGS = {
    '--first-combos': rf'({TARGET}|max)', '--first-attr-combos': TARGET, '--first-runes': TARGET, '--total-combos': r'(0?[1-9]|[1-9][0-9])[+]|max',
    '--combo-policy': r'(auto|off)', '--first-wave-no': TYPES, '--first-wave-have': TYPES, '--first-wave-have-enhanced': TYPES, '--clear-all': TYPES,
    '--shield-rule': r'(clear_all|keep_one|keep:[1-9]|clear_none)', '--stop-rows': r'[0-4](,[0-4]){0,4}', '--stop-cell': rf'{CELL}(\+{CELL}){{0,29}}',
    '--enhanced-cell': rf'{CELL}(\+{CELL}){{0,29}}', '--no-end-cell': rf'{CELL}(\+{CELL}){{0,29}}', '--dissolve-later': rf'{CELL}(\+{CELL}){{0,5}}',
    '--start': CELL, '--end': CELL, '--beam': r'[0-9]{2,4}', '--move-time-ms': r'[1-9][0-9]{3,4}', '--max-path': r'[0-9]{1,2}',
    '--max-moves': r'([1-9]|[1-9][0-9]|1[0-2][0-9])', '--shock-bases': LETTERS, '--l-groups': r'[1-3](,[wfgldh])?', '--squares': r'[34],[wfgldha]',
    '--colour-runes': r'[wfgldh],([1-9]|[12][0-9]|30)'}
ONE_BOARD = ('--stop-cell', '--enhanced-cell', '--no-end-cell', '--dissolve-later', '--start', '--end')   # they name cells: true for one board only
MECHANIC = ('--l-groups', '--squares', '--colour-runes')
PINS = ('--first-combos', '--first-attr-combos', '--first-runes', '--total-combos', '--beam', '--max-path', *MECHANIC)
WITH_MECHANIC = ('--move-time-ms', '--max-moves', '--shield-rule')
SESSION = ('--team', '--arena', '--defender', '--use-team-ignores')   # options of spin.sh that are fields of a session here
ALWAYS = ('--dry', '--no-final', '--team-incomplete-ok')                  # options of spin.sh that the service decides itself (it is always dry; it takes a complete team profile only)
# Work order 127 round 2: the options of spin.sh that open a kind of board and that the app cannot set. A stop of the tools tells the operator to run them ("run again with --sticky"); the
# text for the app never does (app_text). Every option of spin.sh is in FLAGS, SESSION, ALWAYS or here (test_first_live.py compares them).
NOT_HERE = ('--sticky', '--shocked-series')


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


def check_flags(flags):
    """FLAGS ({name: text}) as they are, or a ValueError: the rules of spin.sh."""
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
    return dict(flags)


def bars(frame):
    """The enemy HP bars of FRAME, left to right: [dict(x0, x1, text, upper, lower)]; upper is None without a second bar; '?' is a bar that cannot be read."""
    found, text = enemy.hp_bars(frame), enemy.hp_text(frame)
    out = []
    for (x0, x1, _), part in zip(found, text.split(',') if text else []):
        upper, _, lower = part.rpartition('+')
        number = lambda t: '?' if t == '?' else int(t.rstrip('%'))   # noqa: E731
        out.append(dict(x0=int(x0), x1=int(x1), text=part, upper=number(upper) if upper else None, lower=number(lower)))
    return out


def readable(found):
    return bool(found) and all('?' not in (b['upper'], b['lower']) for b in found)


def sub_wave(before, after, moved=True):
    """('same' | 'ended' | 'unknown', reason). Each HP bar is a sub-wave: `same` only when every bar of BEFORE is still there and did not rise.

    A bar that was full and is full after a move (MOVED) is `unknown`: no damage, or a bar that ended in one move with a full one behind it look the same."""
    if not readable(before) or not readable(after):
        return 'unknown', 'an enemy HP bar cannot be read ' + ('before' if not readable(before) else 'after') + ' the move'
    if len(after) < len(before):
        return 'ended', 'one enemy HP bar less than before'
    if len(after) > len(before) or any(abs(a[k] - b[k]) > enemy.EDGE_SHIFT for a, b in zip(after, before) for k in ('x0', 'x1')):
        return 'unknown', 'the enemy HP bars are at other places than before'
    for a, b in zip(after, before):
        if b['upper'] is not None and a['upper'] is None:
            return 'ended', 'the upper bar of a two-bar enemy is gone'
        if b['upper'] is None and a['upper'] is not None:
            return 'unknown', 'a second bar is above the bar that was read before'
        old, new = (b['upper'], a['upper']) if b['upper'] is not None else (b['lower'], a['lower'])
        if b['upper'] is not None and a['lower'] < b['lower'] - 1:
            return 'unknown', 'the lower bar fell while the upper one is there'
        if new == 0:
            return 'ended', 'an enemy HP bar is empty'
        if new > old + 1:
            return ('ended', 'an enemy HP bar is full again') if new >= enemy.FRESH_PCT else ('unknown', 'an enemy HP bar rose')
        if moved and old >= enemy.FRESH_PCT and new >= enemy.FRESH_PCT:
            return 'unknown', 'an enemy HP bar was full before and after the move: no damage, or the next bar'
    return 'same', 'the same bars, none higher than before'
