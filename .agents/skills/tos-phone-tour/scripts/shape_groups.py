"""Work order 177 (issue #180): the shapes of five runes that the first batch has to make: L (`--l-groups=N[,type]`), T and + (`--shape-groups=T,N[,type]`), around one move of the tools.

The rule of the game (L字限盾, T字限盾, 十字限盾): N groups or more of the FIRST batch are each exactly the shape, five runes of one type. A group is the runes that clear together and touch, so a sixth rune that clears
with them takes the shape away. Each place and each direction counts.

  counted(options, text)     the second look at the finished plan, by code that is not the search (plan_replay): a plan without the shapes that were asked for is a Stop before any touch
  after_move(text, frame)    after the move: which shapes were in the first batch, with their type and direction, and if the runes that stay are where the plan has them (`landing`). The line of actions.log that decides if
                             a live move proves a shape (bridge/first_live.py)
"""
import re

import plan_replay
import turn

OPTION = re.compile(r'--(?:l-groups=([1-3])(?:,([wfgldh]))?|shape-groups=([T+]),([1-3])(?:,([wfgldh]))?)')
NAMES = {letter: name for name, letter in plan_replay.LETTER.items()}
STEMS = {(0, 1): 'upright', (0, -1): 'upside down', (1, 0): 'on its side', (-1, 0): 'on its side'}   # where the two runes of a T go from the middle of its three


def asked(options):
    """(shape, number, type as a letter or '') of the OPTIONS of a move, or None: no shape of five is asked for."""
    found = next((m for m in map(OPTION.fullmatch, options) if m), None)
    if found is None:
        return None
    number, colour, shape, count, one = found.groups()
    return (shape, int(count), one or '') if shape else ('L', int(number), colour or '')


def shape_of(cells):
    """(L, T or +, its direction in words) of the CELLS [(x, y)] of one group, or None. With five cells the arms from one of them say it: + has four of one rune, T two opposite ones of one rune and one of two, L two
    of two runes with a corner between them."""
    cells = set(cells)
    if len(cells) != 5:
        return None
    for x, y in cells:
        arms = {}
        for dx, dy in ((1, 0), (0, 1), (-1, 0), (0, -1)):
            n = next(n for n in range(1, 6) if (x + n * dx, y + n * dy) not in cells) - 1
            if n:
                arms[dx, dy] = n
        long = [arm for arm, n in arms.items() if n == 2]
        if sorted(arms.values()) == [1, 1, 1, 1]:
            return '+', ''
        if sorted(arms.values()) == [1, 1, 2] and (-long[0][0], -long[0][1]) not in arms:
            return 'T', STEMS[long[0]]
        if sorted(arms.values()) == [2, 2] and long[0][0] * long[1][0] + long[0][1] * long[1][1] == 0:
            return 'L', ''
    return None


def found(text, shape, colour=''):
    """(problem, [(type as a letter, direction, cells)]) of the groups of the first batch of the plan log TEXT that are exactly SHAPE, of the type COLOUR when it is given. PROBLEM: the numbers of the plan are not those
    of the second count; nobody knows then which of the two is right."""
    problem, batch = plan_replay.first_batch(text)
    if problem:
        return problem, None
    shaped = [(letter, shape_of(cells), sorted(cells, key=lambda c: (c[1], c[0]))) for letter, cells in batch]
    return None, [(letter, kind[1], cells) for letter, kind, cells in shaped if kind and kind[0] == shape and colour in ('', letter)]


def counted(options, text):
    """The finished plan of the log TEXT, looked at again by code that is not the solver: the groups that the OPTIONS ask for are in its first batch. Without such an option nothing is asked."""
    want = asked(options)
    if want is None:
        return
    shape, number, colour = want
    of = f' of {NAMES[colour]}' if colour else ''
    problem, groups = found(text, shape, colour)
    said = re.search(r'^\[TOS\] (?:L|SHAPE)_GROUPS_RESULT=(\d+)/(\d+) ok$', text, re.M)
    if problem is None and len(groups) < number:
        problem = f'the first batch has {len(groups)} {shape} group(s){of}, and {number} are asked for'
    elif problem is None and (said is None or (int(said[1]), int(said[2])) != (len(groups), number)):
        problem = f'the first batch has {len(groups)} {shape} group(s){of}, and the plan says {said[1] + " of " + said[2] if said else "nothing"}'
    if problem:
        raise turn.Stop(f'shape_count: the shapes of the plan are counted in two ways, and they differ: {problem}')


def after_move(text, frame, why=None, grid=False):
    """After a move for shapes: the line for the log, from the plan log TEXT and FRAME, the picture of the board at rest (WHY, GRID: `landing`). None without such a target, or when the plan cannot be read again."""
    target = re.search(r'^\[TOS\] MECH_TARGET=(?:l|shape)-groups shape=([LT+]) groups=(\d) colour=(\w+)', text or '', re.M)
    if not target:
        return None
    problem, groups = found(text, target[1], plan_replay.LETTER.get(target[3], ''))
    if problem or not groups:
        return None
    words = '; '.join(f'{NAMES[letter]}{" " + way if way else ""} at ' + ' '.join(f'{x},{y}' for x, y in cells) for letter, way, cells in groups)
    return f'the first batch of the plan has {len(groups)} {target[1]} ({target[2]} asked for): {words} | {landing(text, frame, why, grid)[0]}'


def landing(text, frame, why=None, grid=False):
    """(words, how many new runes cleared on their way: 0, 1 or None: nobody can say it). Are the runes that stay where the plan has them on FRAME, the picture of the board at rest? That says nothing about the whole
    path: a finger that stopped some steps early can leave the same runes (issue #195, L1). FRAME None: there is no such picture. WHY: other words for that. GRID: the plan is one for the green grid, so only its first
    batch clears, also when FRAME does not show the grid (the owner had said that it is there). The settled board also holds what the enemy did to it, so a cell that differs can have that reason too: the numbers say
    how many."""
    if why or frame is None:
        return why or 'no still board of a battle is on the picture after the move', None
    import spin_one   # (it imports this module)
    import special_cells
    import turned_runes
    plan = plan_replay.played(text)
    if plan is None:
        return 'not decided: the board of the plan cannot be read again', None
    try:
        clean, shown = spin_one.take_grid(frame)
        seen = turned_runes.read(clean)
    except (turn.Stop, special_cells.Refused):
        return 'not decided: the board after the move could not be read', None
    if sum(letter is not None for letter in seen.values()) < 20:
        return 'not decided: the board after the move could not be read', None
    before, path, still, dead = plan
    here, stay, fell, _ = turned_runes.landed(before, path, seen, plan_replay.twos(text), plan_replay.kind(text), still, dead, last=1 if shown or grid else None)
    if fell == 0:
        return f'the runes that stay are where the plan has them: {here} of {stay}', fell
    if fell == 1:
        return f'the runes that stay are where the plan has them, when one new rune cleared on its way ({here} of {stay} without that)', fell
    return f'NOT all runes that stay are where the plan has them: {here} of {stay} (new runes cleared too, the enemy changed the board, or the finger went another way)', None
