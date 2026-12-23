"""Work order 120: the solver flags that the app may send, and the reading of the enemy HP bars as sub-waves."""
import re
import seam  # noqa: F401  (the import path of the tools)
import enemy
import wave_change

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
    """The enemy HP bars of FRAME, left to right: [dict(x0, x1, text, upper, lower)]; upper is None without a second bar; '?' is a bar that cannot be read. Every bar of every enemy:
    enemy.hp_stack, the reading of the wave signal of the tools (work order 126)."""
    show = lambda value: '?' if value == '?' else f'{value}%'   # noqa: E731
    return [dict(x0=int(x0), x1=int(x1), text=show(lower) if upper is None else f'{show(upper)}+{show(lower)}', upper=upper, lower=lower) for x0, x1, lower, upper in enemy.hp_stack(frame)]


def stack(found):
    """The bars of `bars` as wave_change reads them: [(x0, x1, lower, upper)]."""
    return [(b['x0'], b['x1'], b['lower'], b['upper']) for b in found]


def readable(found):
    return wave_change.readable(stack(found))


def sub_wave(before, after, moved=True):
    """('same' | 'ended' | 'unknown', reason). Each HP bar is a sub-wave: `same` only when every bar of BEFORE is still there and did not rise. The rule is wave_change.sub_wave, the ONE
    rule of the tools and the service (work order 126): the wave signal of the tools gives the same answer for the same two frames (`Verdict.sub_wave`).

    A bar that was full and is full after a move (MOVED) is `unknown`: no damage, or a bar that ended in one move with a full one behind it look the same."""
    return wave_change.sub_wave(stack(before), stack(after), moved)
