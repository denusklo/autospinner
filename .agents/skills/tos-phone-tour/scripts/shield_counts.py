"""Work order 179 (issue #183): the demands of five shields of the game, around one move of the tools.

  --first-runes=N or N+             首消 N 粒數盾: exactly N runes clear in the first batch, or N at least
  --first-wave-have-enhanced=w,f    強化盾: the first batch clears an ENHANCED rune of each of these types
  --type-runes=w,6                  ≥N 粒 X 符石盾: N runes of the type at least clear in the whole move, in all groups and all batches together
  --equal-groups=w,f                連擊相等盾: the first batch has the same number of groups of each of these types, one at least
  --most-combos=4                   ≤N 連擊盾: N combos at most in the whole move
`,first` behind a value of --type-runes and --most-combos: only the first batch clears (the green grid; `first_batch` makes it).

  counted(options, text)     the second look at the finished plan, by code that is not the search (plan_replay): a plan that does not meet one of them, or that says another number, is a Stop before any touch
  first_batch(options)       the options of a wave in which only the first batch clears
  bright(options, frame)     the enhanced runes of the planning picture for --first-wave-have-enhanced. The reader of the solver has no look for an enhanced Wood rune, and it stops at an enhanced Dark one. The reader
                             of the tools knows both (the one that accepts such a rune in each plan: turn.enhanced_letters), so it alone says it: `--enhanced-only`
  after_move(text, frame)    after the move: which of the demands the plan met, with its numbers, and if the runes that stay are where the plan has them (shape_groups.landing). The line of actions.log that decides if a
                             live move proves such a rule (bridge/first_live.py)
"""
import re

import plan_replay
import turn

OPTIONS = ('--first-runes', '--first-wave-have-enhanced', '--type-runes', '--equal-groups', '--most-combos')
NAMES = {letter: name for name, letter in plan_replay.LETTER.items()}
FIRST = ',first'


def asked(options):
    """{option: value} of the demands in the OPTIONS of a move, in the order of OPTIONS above."""
    given = {name: value for name, _, value in (o.partition('=') for o in options)}
    return {name: given[name] for name in OPTIONS if name in given}


def first_batch(options):
    """OPTIONS for a wave in which only the first batch clears: the runes of --type-runes and the combos of --most-combos count there, and no new rune makes a combo."""
    return [o + FIRST if o.partition('=')[0] in ('--type-runes', '--most-combos') and not o.endswith(FIRST) else o for o in options]


def bright(options, frame, special=(), marked=()):
    """OPTIONS with the enhanced runes of FRAME as `--enhanced-cell`, for a wave that asks for them; else OPTIONS as they are. They are the cells that the user typed, those that the caller has confirmed (MARKED), those
    that the reader of the tools names, and the enhanced race runes (the eye badge). No other rune is one for the solver. SPECIAL: the cells with a mark of their own (frozen, shielded, set by the owner, ...): never."""
    if '--first-wave-have-enhanced' not in asked(options):
        return options
    import special_cells
    special, cells = set(map(tuple, special)), {tuple(map(int, cell.split(','))) for o in options if o.startswith('--enhanced-cell=') for cell in o.partition('=')[2].split('+')} | set(map(tuple, marked))
    rest = [(x, y) for y in range(5) for x in range(6) if (x, y) not in special | cells]
    cells |= set(turn.enhanced_letters(frame, rest)) | {tuple(cell) for cell in special_cells.badges_of(frame).accepted if tuple(cell) in rest}
    named = '+'.join(f'{x},{y}' for x, y in sorted(cells, key=lambda c: (c[1], c[0])))
    return [o for o in options if not o.startswith('--enhanced-cell=')] + ['--enhanced-only'] + (['--enhanced-cell=' + named] if named else [])


def _enhanced(text, options=()):
    """The cells of the enhanced runes when the finger lifts, or None: the plan log TEXT does not name them. They are those of its line ENHANCED_CELLS, carried along its path: a mark moves with its rune. With
    `--enhanced-only` in OPTIONS (`bright`): only those that the tools named."""
    said, path = re.search(r'^\[TOS\] ENHANCED_CELLS=((?:\d,\d:\w+ ?)+)', text, re.M), re.search(r'^\[TOS\] PATH=(.*)$', text, re.M)
    if said is None or path is None:
        return None
    here = {tuple(map(int, cell.partition(':')[0].split(','))) for cell in said[1].split()}
    if '--enhanced-only' in options:
        here &= {tuple(map(int, cell.split(','))) for o in options if o.startswith('--enhanced-cell=') for cell in o.partition('=')[2].split('+')}
    board = {(x, y): (x, y) in here for y in range(5) for x in range(6)}
    return {cell for cell, mark in plan_replay.moved(board, [tuple(map(int, cell.split(','))) for cell in path[1].split()]).items() if mark}


def _said(text, line):
    """The words of the result LINE of the plan log TEXT, without `ok`; None: the line is not there, or it does not end in ok."""
    found = re.search(rf'^\[TOS\] {line}=(.*) ok$', text, re.M)
    return found[1] if found else None


def judged(options, text):
    """(problem, [(met, words, the plan says the same)]) of the demands in OPTIONS for the plan of the log TEXT, counted by the rule of the game. PROBLEM: the numbers of the plan are not those of this count at all."""
    want = asked(options)
    problem, first = plan_replay.first_batch(text) if want else (None, [])
    _, batches = plan_replay.groups(text) if want and not problem else (None, None)
    if problem:
        return problem, []
    out = []
    for name, value in want.items():
        only = value.endswith(FIRST)
        colours = plan_replay.letters(value.removesuffix(FIRST)) if name in ('--first-wave-have-enhanced', '--equal-groups') else ''
        if name == '--first-runes':
            n, least = sum(len(cells) for _, cells in first), int(value.rstrip('+'))
            solve = re.search(r'^\[TOS\] SOLVE .*\bfirstRunes=(\d+)', text, re.M)
            out.append((n >= least if value.endswith('+') else n == least, f'{n} runes in the first batch ({"at least " if value.endswith("+") else ""}{least} asked for)', solve is not None and int(solve[1]) == n))
        elif name == '--first-wave-have-enhanced':
            marks = _enhanced(text, options)
            n = {c: sum(cell in (marks or ()) for letter, cells in first if letter == c for cell in cells) for c in colours}
            out.append((marks is not None and all(n.values()), 'enhanced runes in the first batch: ' + ', '.join(f'{NAMES[c]} {k}' for c, k in n.items()),
                        dict(re.findall(r'(\w+):(\d+)', _said(text, 'FIRST_WAVE_HAVE_ENHANCED_RESULT') or '')) == {NAMES[c]: str(k) for c, k in n.items()}))
        elif name == '--type-runes':
            colour, least = value.split(',')[0], int(value.split(',')[1])
            each = [sum(runes for letter, runes in batch if letter == colour) for batch in batches]
            here, n = each[0] if each else 0, sum(each[:1] if only else each)
            out.append((n >= least, f'{n} {NAMES[colour]} runes{" in the first batch" if only else f", {here} of them in the first batch"} (at least {least} asked for)',
                        _said(text, 'TYPE_RUNES_RESULT') == f'{NAMES[colour]} {n} of {least} at least (first batch {here})'))
        elif name == '--equal-groups':
            n = {c: sum(letter == c for letter, _ in first) for c in colours}
            out.append((len(set(n.values())) == 1 and 0 not in n.values(), 'groups in the first batch: ' + ', '.join(f'{NAMES[c]} {k}' for c, k in n.items()),
                        dict(re.findall(r'(\w+):(\d+)', _said(text, 'EQUAL_GROUPS_RESULT') or '')) == {NAMES[c]: str(k) for c, k in n.items()}))
        else:
            most, n = int(value.split(',')[0]), len(first) if only else sum(map(len, batches))
            out.append((0 < n <= most, f'{n} combos{" in the first batch" if only else ""} (at most {most} asked for)', _said(text, 'MOST_COMBOS_RESULT') == f'{n} of {most} at most'))
    return None, out


def counted(options, text):
    """The finished plan of the log TEXT, looked at again by code that is not the solver: it meets each demand of the OPTIONS, and it says the numbers of this count. Without such an option nothing is asked; a plan log
    that names a demand that the wave does not have is a difference too."""
    want = asked(options)
    named = {'--type-runes': 'TYPE_RUNES', '--equal-groups': 'EQUAL_GROUPS', '--most-combos': 'MOST_COMBOS'}
    more = [option for option, line in named.items() if option not in want and re.search(rf'^\[TOS\] {line}=', text or '', re.M)]
    if not want and not more:
        return
    problem, found = judged(options, text)
    if problem is None:
        problem = f'the solver was asked for {more[0]}, and the wave is not' if more else next((words if not met else f'{words}, and the plan says another number' for met, words, same in found if not (met and same)), None)
    if problem:
        raise turn.Stop(f'shield_count: the demand of the shield is counted in two ways, and they differ: {problem}')


def after_move(options, text, frame, why=None, grid=False):
    """After a move with one of these demands (OPTIONS): the line for the log, from the plan log TEXT and FRAME, the picture of the board at rest (WHY, GRID: shape_groups.landing). None without a demand, or when the plan
    cannot be read again. What the runes that fell in did is not on the picture: when every rune that stays is in place, none of them cleared, and then the combos of the plan are all that there were."""
    import shape_groups   # (it imports spin_one when it is asked, and spin_one imports this module)
    problem, found = judged(options, text)
    if problem or not found:
        return None
    landed, fell = shape_groups.landing(text, frame, why, grid)
    words = '; '.join(f'{words}: {"met" if met else "NOT met"} by the plan' for met, words, _ in found)
    most = asked(options).get('--most-combos', FIRST)
    if not most.endswith(FIRST) and not why:
        n = sum(map(len, plan_replay.groups(text)[1]))
        words += ('; no new rune cleared, so these are all the combos' if fell == 0 else f'; one new rune cleared on its way, so {n} or {n + 1} combos came' if fell == 1 else '; how many combos the new runes made is not on the picture')
    return f'{words} | {landed}'
