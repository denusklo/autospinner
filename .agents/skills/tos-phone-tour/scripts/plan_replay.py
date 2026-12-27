"""Work orders 168 and 170: the combos of a finished plan, and what clears in it, counted again by the rule of the game. No code of the solver, no picture, no device.

The rule: runes of one colour that stand in a line of three or more, in a row or in a column, clear. For a colour of 2消 (the team clears it in twos: `--2-match`) a line of TWO is enough. Lines of one
colour that touch are ONE combo. All of them clear at once: that is a batch. Then the runes above fall, and what stands in a line now is the next batch, until nothing does. Runes that fall in from
above are not counted: nobody knows them before the move. A frozen rune moves and falls as every rune and never clears. A colour under the no-entry sign never clears, and nothing in a thorn column does.
2消 has three kinds (`--2-match-when`): in every batch (`all`), in the first batch only (`first`), or in every batch but the first (`later`). In the other batches the colour needs three, as each colour.

`check` holds a plan log against this count: spin_one.py asks it before a plan with 2消 goes on, because what the solver counts as a clear decides what is played.
`keeps` does it for a wave that KEEPS colours (work order 170, `--keep`): no rune of them clears in any batch of the plan, and the move clears something.
`turned` does it for a move in which the first N touched runes TURN into the type of the start rune (work order 173, `--convert=start:N`, 轉化): each count here plays the route with that rule, before the first
batch, when the plan log says it (its line CONVERT_TARGET=start:N).
"""
from collections import Counter, namedtuple
import re

LETTER = {'Water': 'w', 'Fire': 'f', 'Wood': 'g', 'Light': 'l', 'Dark': 'd', 'Heart': 'h'}
FROZEN = '#'   # a rune without a colour: it can stand in no line
KINDS = ('all', 'first', 'later')
NOTHING = 'the move clears nothing'
Batch = namedtuple('Batch', 'combos cells colours')   # colours: the letters of the runes that clear in it


def letters(value):
    """The colours of an option (`h,w` or `heart,water`) as letters."""
    return ''.join(dict.fromkeys(LETTER.get(name.strip().capitalize(), name.strip().lower()) for name in (value or '').split(',') if name.strip()))


def twos(text):
    """The colours that clear in twos in the plan log TEXT (its line TWO_MATCH=), as letters; '' without that line."""
    said = re.search(r'^\[TOS\] TWO_MATCH=([A-Za-z,]+)', text or '', re.M)
    return letters(said[1]) if said else ''


def kind(text):
    """In which batches the colours of `twos` clear in twos, by the plan log TEXT (its line TWO_MATCH_WHEN=; without it: in all)."""
    said = re.search(r'^\[TOS\] TWO_MATCH_WHEN=(\w+)', text or '', re.M)
    return said[1] if said else 'all'


def kept(text):
    """The colours that the plan log TEXT keeps on the board (its line KEEP=, work order 170), as letters; '' without that line."""
    said = re.search(r'^\[TOS\] KEEP=([A-Za-z,]+)', text or '', re.M)
    return letters(said[1]) if said else ''


def turns(text):
    """N of the plan log TEXT: the first N moves turn the entered rune into the type of the start rune (its line CONVERT_TARGET=start:N, work order 173); 0 without that line."""
    said = re.search(r'^\[TOS\] CONVERT_TARGET=start:(\d+)\b', text or '', re.M)
    return int(said[1]) if said else 0


def stays(text):
    """(colours, percent, falls) of the line KEEP_RISK= of the plan log TEXT (work order 170, 天降): in how many of the falls that the solver played every kept rune stays. None without that line."""
    said = re.search(r'^\[TOS\] KEEP_RISK=([a-z,]+) stays in (\d+)% of (\d+) falls', text or '', re.M)
    return (letters(said[1]), int(said[2]), int(said[3])) if said else None


def holds(text):
    """(combos, percent, falls) of the line MOST_COMBOS_RISK= of the plan log TEXT (work order 179, `--most-combos`): in how many of the falls that the solver played there are not more combos. None without that line."""
    said = re.search(r'^\[TOS\] MOST_COMBOS_RISK=(\d+) holds in (\d+)% of (\d+) falls', text or '', re.M)
    return tuple(map(int, said.groups())) if said else None


def wished(text):
    """(colours, cleared, of, first batch) of the line PREFER_RESULT= of the plan log TEXT (work order 170, `--prefer`): how many runes of the wished colours the plan clears. None without that line."""
    said = re.search(r'^\[TOS\] PREFER_RESULT=([a-z,]+) (\d+) of (\d+) \(first batch (\d+)\)', text or '', re.M)
    return (letters(said[1]), *map(int, said.groups()[1:])) if said else None


def wish_worth(text):
    """What the wished runes of the plan log TEXT are worth beside its combos (`--prefer`: PREFER_RESULT, at the price of the line PREFER=); 0 without a wish."""
    found, price = wished(text), re.search(r'^\[TOS\] PREFER=.* one of them is worth ([\d.]+) combo', text or '', re.M)
    return found[1] * float(price[1]) if found and price else 0


def twos_in(batch, two, when='all'):
    """The colours of TWO that clear in twos in batch number BATCH (1 is the first), for the kind WHEN."""
    if when not in KINDS:
        raise ValueError(f'no kind of 2消: {when!r}')
    return two if when == 'all' or (when == 'first') == (batch == 1) else ''


def need(colour, two=''):
    """How many runes of COLOUR in a line clear. TWO: the colours that clear in twos in this batch."""
    return 2 if colour in two else 3


def in_line(board, two='', still=()):
    """The cells that clear now. BOARD: {(x, y): letter}; a cell that is not there is empty. TWO: the colours that clear in twos in this batch. STILL: the columns in which nothing clears."""
    out = set()
    for (x, y), colour in board.items():
        if colour == FROZEN:
            continue
        for dx, dy in ((1, 0), (0, 1)):
            line = [(x + i * dx, y + i * dy) for i in range(need(colour, two))]
            if all(board.get(cell) == colour and cell[0] not in still for cell in line):
                out.update(line)
    return out


def parts(board, cells):
    """The groups that the CELLS make, each one as the list of its cells: cells of one colour that touch are one group."""
    left, out = set(cells), []
    while left:
        part = [left.pop()]
        for x, y in part:   # (the list grows while it is read)
            for near in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if near in left and board[near] == board[x, y]:
                    left.discard(near)
                    part.append(near)
        out.append(part)
    return out


def combos(board, cells):
    """How many groups the CELLS make."""
    return len(parts(board, cells))


def batches(board, two='', still=(), when='all'):
    """[Batch] of BOARD: the combos and the cells of each batch, until nothing stands in a line. WHEN: in which batches the colours of TWO clear in twos."""
    board, out = dict(board), []
    while True:
        cells = in_line(board, twos_in(len(out) + 1, two, when), still)
        if not cells:
            return out
        out.append(Batch(combos(board, cells), cells, ''.join(sorted({board[cell] for cell in cells}))))
        board = fallen(board, cells)


def fallen(board, cells):
    """BOARD after the runes of CELLS are gone and the runes above them fell. Nothing new falls in."""
    out = {}
    for x in range(6):
        stay = [board[x, y] for y in range(4, -1, -1) if (x, y) in board and (x, y) not in cells]
        out.update({(x, 4 - n): rune for n, rune in enumerate(stay)})
    return out


def moved(board, path, turns=0, into=None):
    """BOARD after the finger went along PATH: each step changes the places of two runes. TURNS (work order 173): each of the first so many steps first turns the rune that the finger enters into the type of the
    start rune (INTO: into this type, `--convert=wood:N`). The start rune keeps its type and does not count, and a rune that is entered again counts again."""
    board, start = dict(board), into or board[path[0]]
    for step, (one, two) in enumerate(zip(path, path[1:]), 1):
        if step <= turns:
            board[two] = start
        board[one], board[two] = board[two], board[one]
    return board


def _rows(text, name):
    """{(x, y): token} of the five lines NAME0= to NAME4= of a plan log, or None."""
    rows = re.findall(rf'^\[TOS\] {name}([0-4])=(.*)$', text, re.M)
    cells = {(x, int(y)): token.strip() for y, row in rows for x, token in enumerate(row.split(','))}
    return cells if [y for y, _ in rows] == list('01234') and len(cells) == 30 and max(x for x, _ in cells) == 5 else None


def _letter(token):
    """The colour of a token of the log: a plain rune, a frozen one (`Fire#2`, `Frozen`) or one with a glass shield (`Dark+`: it clears as every rune). Another mark: None."""
    if re.fullmatch(r'(?:[A-Z][a-z]+#[1-3]?|Frozen)', token):
        return FROZEN
    return LETTER.get(token.removesuffix('+'))


def leads(text, path):
    """Issue #163: None when PATH, played on the BOARD_ROW lines of the plan log TEXT, leaves the board of its BOARD_AFTER_ROW lines, else one line. It looks at the colours only: the mark behind a colour can
    belong to the rune (`Dark+`) or to the cell (`Dark*`). A log without BOARD_AFTER_ROW lines (a plan typed by hand) has nothing to compare with."""
    if not re.search(r'^\[TOS\] BOARD_AFTER_ROW', text, re.M):
        return None
    start, after = _rows(text, 'BOARD_ROW'), _rows(text, 'BOARD_AFTER_ROW')
    if None in (start, after):
        return 'the plan log is not complete: the board before or after the move is missing'
    colour = lambda token: 'Frozen' if _letter(token) == FROZEN else re.match(r'\??[A-Za-z]*', token)[0]   # noqa: E731
    named = re.search(r'^\[TOS\] CONVERT_TARGET=([A-Z][a-z]+) count=(\d+|max)', text, re.M)   # `--convert=wood:5`: the first five entered runes turn into Wood, whatever the start rune is
    here = moved({cell: colour(token) for cell, token in start.items()}, path, *((len(path) if named[2] == 'max' else int(named[2]), named[1]) if named else (turns(text),)))
    known = lambda name: name in LETTER or name == 'Frozen'   # noqa: E731  (`Hurricane` names the cell, and no rune)
    wrong = sorted((cell for cell, token in after.items() if here[cell] != colour(token) and known(here[cell]) and known(colour(token))), key=lambda cell: (cell[1], cell[0]))
    return None if not wrong else 'the path leaves another board than the plan says: ' + ' '.join(f'{x},{y}:{here[x, y]}/{after[x, y]}' for x, y in wrong)


def _name(two, when):
    return (', '.join(name for name, letter in LETTER.items() if letter in two) or 'no colour') + {'all': '', 'first': ' in the first batch only', 'later': ' in each batch but the first'}.get(when, f' ({when})')


def check(text, want, when='all'):
    """None when the plan of the log TEXT is what this count says too, else one line that names the first thing that differs: the colours of 2消 and their batches (WANT and WHEN: those that the wave asked for), the board that the
    finger leaves, the cells and the combos of the first batch, the combos of all batches. A line that is missing, or a rune that this count does not know, is a difference as well."""
    if (set(twos(text)), kind(text)) != (set(want), when):
        return f'the solver counted with 2消 for {_name(twos(text), kind(text))}, and the wave asks for {_name(want, when)}'
    return _counted(text, want, when)[0]


def _counted(text, want, when):
    """(what `check` says about the numbers of the plan of the log TEXT, or None; the batches of this count, or None when they cannot be counted)."""
    start, after = _rows(text, 'BOARD_ROW'), _rows(text, 'BOARD_AFTER_ROW')
    path, first, solve = (re.search(rf'^\[TOS\] {name}(.*)$', text, re.M) for name in ('PATH=', 'FIRST_WAVE_CLEARED=', 'SOLVE '))
    if None in (start, after, path, first, solve):
        return 'the plan log is not complete', None
    counts = dict(re.findall(r'\b(first|combos)=(\d+)', solve[1]))
    if set(counts) != {'first', 'combos'}:
        return 'the plan log does not say its combos', None
    sealed, dead = re.search(r'^\[TOS\] SEALED_COLS=\[([0-5,]*)\]', text, re.M), re.search(r'^\[TOS\] NO_SOLVABLE=([A-Za-z,]+)', text, re.M)
    still, dead = {int(c) for c in re.findall(r'\d', sealed[1])} if sealed else set(), letters(dead[1]) if dead else ''
    boards = []
    for rows in (start, after):
        board = {cell: _letter(token) for cell, token in rows.items()}
        unknown = [f'{x},{y}:{rows[x, y]}' for (x, y), letter in board.items() if letter is None]
        if unknown:
            return 'runes that the second count does not know: ' + ' '.join(unknown), None
        boards.append(board)
    cells = lambda found: [tuple(map(int, cell.split(','))) for cell in found.split()]   # noqa: E731
    here = moved(boards[0], cells(path[1]), turns(text))
    if here != boards[1]:
        return 'the path leaves another board than the plan says: ' + ' '.join(f'{x},{y}' for x, y in sorted(here) if here[x, y] != boards[1][x, y]), None
    found = batches({cell: FROZEN if letter in dead else letter for cell, letter in here.items()}, want, still, when)
    mine = found[0].cells if found else set()
    if mine != set(cells(first[1])):
        return 'the first batch clears other cells: ' + ' '.join(f'{x},{y}' for x, y in sorted(mine ^ set(cells(first[1])))), found
    for name, count, said in (('the first batch', found[0].combos if found else 0, counts['first']), ('all batches', sum(batch.combos for batch in found), counts['combos'])):
        if count != int(said):
            return f'{name}: {count} combos by the second count, {said} in the plan', found
    return None, found


def played(text):
    """(the board of the plan log TEXT as {(x, y): letter}, its route, the columns in which nothing clears, the colours that never clear as letters), for a look at the board after the move (turned_runes.py). None when
    the log does not say it, or has a rune that no count here knows."""
    start, path = _rows(text, 'BOARD_ROW'), re.search(r'^\[TOS\] PATH=(.*)$', text or '', re.M)
    board = {cell: _letter(token) for cell, token in (start or {}).items()}
    if path is None or len(board) != 30 or None in board.values():
        return None
    sealed, dead = re.search(r'^\[TOS\] SEALED_COLS=\[([0-5,]*)\]', text, re.M), re.search(r'^\[TOS\] NO_SOLVABLE=([A-Za-z,]+)', text, re.M)
    return board, [tuple(map(int, cell.split(','))) for cell in path[1].split()], {int(c) for c in re.findall(r'\d', sealed[1])} if sealed else set(), letters(dead[1]) if dead else ''


def turned(text, asked, want='', when='all', keep='', every='', no_touch=()):
    """Work order 173 (轉化): None when the plan of the log TEXT is right about the runes that turn, by this count, else one line. The solver must have counted with exactly ASKED turning moves. They enter plain
    runes only, and the route starts on one: no recording shows what a turning touch does to a rune with a mark (NO_TOUCH: the cells that the caller knows, beside the marks in the board of the log). No rune of
    KEEP or EVERY (the colours that stay, and those of which every rune clears in the first batch) turns into another one. Then the numbers of the plan, as `check`; WANT and WHEN: 2消 of the wave."""
    if turns(text) != asked:
        return f'the solver counted with {turns(text)} runes that turn, and the wave has {asked}'
    start, path = _rows(text, 'BOARD_ROW'), re.search(r'^\[TOS\] PATH=(.*)$', text, re.M)
    if start is None or path is None:
        return 'the plan log is not complete'
    route = [tuple(map(int, cell.split(','))) for cell in path[1].split()]
    touched = route[:asked + 1] if asked else []
    marked = [cell for cell in dict.fromkeys(touched) if start.get(cell) not in LETTER or cell in no_touch]
    if marked:
        return 'the route starts on a rune with a mark, or turns one: ' + ' '.join(f'{x},{y}' for x, y in marked)
    if touched:
        first = LETTER[start[touched[0]]]
        lost = {LETTER[start[cell]] for cell in touched[1:]} & (set(keep) | set(every)) - {first}   # (no rune changes its place before a move enters it, and a cell that is entered again has the start type then)
        if lost:
            return f'a turned rune was one that must stay or clear: {_name("".join(lost), "all")}'
    problem, found = _counted(text, want, when)
    if problem:
        return problem
    after, gone = {cell: _letter(token) for cell, token in _rows(text, 'BOARD_AFTER_ROW').items()}, found[0].cells if found else set()
    left = sorted(cell for cell, colour in after.items() if colour in every and cell not in gone) if asked else []
    return None if not left else 'a rune that must clear in the first batch stays: ' + ' '.join(f'{x},{y}' for x, y in left)


def keeps(text, keep, want='', when='all', first_only=False):
    """Work order 170: None when the plan of the log TEXT keeps every rune of the colours KEEP (letters), by this count, else one line. The solver must have been asked for exactly these colours, the
    numbers of the plan must be the ones of this count (as `check`; WANT and WHEN: 2消 of the wave, where a pair is a clear too), no kept colour clears in any batch, and the move clears something.
    FIRST_ONLY: under the green grid only the first batch clears, so the solver was asked for the first batch (its line FIRST_WAVE_NO=), and this count looks at that batch."""
    asked = kept(text) if not first_only else letters((re.search(r'^\[TOS\] FIRST_WAVE_NO=([A-Za-z,]+)', text or '', re.M) or [None, ''])[1])
    if not (set(asked) == set(keep) or first_only and set(asked) >= set(keep)):
        return f'the solver was asked to keep {_name(asked, "all")}, and the wave keeps {_name(keep, "all")}'
    problem = check(text, want, when)
    if problem:
        return problem
    found = _counted(text, want, when)[1][:1 if first_only else None]
    for number, batch in enumerate(found, 1):
        lost = set(keep) & set(batch.colours)
        if lost:
            return f'batch {number} clears runes that must stay: {_name("".join(lost), "all")}'
    return None if found else NOTHING


def prefers(text, types, want='', when='all', first_only=False):
    """Work order 170 (`--prefer`): None when the numbers of the line PREFER_RESULT of the log TEXT are the ones of this count, for the wished colours TYPES (letters), else one line. A wish is never a reason to
    refuse a plan for what it clears: only numbers that are not true are. FIRST_ONLY: the green grid, where the first batch alone counts. `N of M`: M is the number of these runes on the board that the finger leaves
    (review 173, H1). A path only moves runes, so it is the number of the board of now; with turned runes (work order 173) it is another one, and the solver counts there too."""
    said = wished(text)
    if said is None or set(said[0]) != set(types):
        return f'the solver was asked to clear many of {_name(said[0] if said else "", "all")}, and the wave wants {_name(types, "all")}'
    problem = check(text, want, when)
    if problem:
        return problem
    after = {cell: _letter(token) for cell, token in _rows(text, 'BOARD_AFTER_ROW').items()}   # (`check` has played the path to exactly this board)
    found, runes, there = _counted(text, want, when)[1], [], sum(letter in types for letter in after.values())
    for batch in found:
        runes.append(sum(after[cell] in types for cell in batch.cells))
        after = fallen(after, batch.cells)
    mine = (runes[0] if first_only and runes else sum(runes), there, runes[0] if runes else 0)
    return None if mine == said[1:] else f'{mine[0]} of {mine[1]} runes clear by the second count ({mine[2]} in the first batch), {said[1]} of {said[2]} ({said[3]}) in the plan'


def groups(text, first_only=False):
    """(problem, batches) of the plan of the log TEXT for the screen of the phone (work order 172, issue #165). BATCHES: for each batch its groups as (letter, how many runes); they are the groups that `check`
    counts, from the same call. PROBLEM: what `check` says about the numbers of the plan; the batches are None then, because nobody knows which of the two counts is right. FIRST_ONLY: the green grid, where
    no batch after the first one clears."""
    problem, found = _counted(text, twos(text), kind(text))
    if problem:
        return problem, None
    board, out = {cell: _letter(token) for cell, token in _rows(text, 'BOARD_AFTER_ROW').items()}, []
    for batch in found[:1 if first_only else None]:
        out.append([(board[part[0]], len(part)) for part in parts(board, batch.cells)])
        board = fallen(board, batch.cells)
    return None, out


def first_batch(text):
    """(problem, [(letter, [cells])]) of the plan of the log TEXT (work order 177): the groups of its first batch with their cells, for a rule about the SHAPE of a group (shape_groups.py). PROBLEM: as `groups`."""
    problem, found = _counted(text, twos(text), kind(text))
    if problem:
        return problem, None
    board = {cell: _letter(token) for cell, token in _rows(text, 'BOARD_AFTER_ROW').items()}
    return None, [(board[part[0]], part) for part in parts(board, found[0].cells if found else ())]


def left_to_clear(text, blocked, want='', when='all'):
    """{letter: number} of the runes on the board of the log TEXT that could make a combo of the first batch: the colours that are not in BLOCKED and have runes enough for one line. Empty: a proof that
    no path clears anything there (a path only moves the runes). None: the board of the log cannot be read."""
    rows = _rows(text, 'BOARD_ROW')
    if rows is None:
        return None
    counts, two = Counter(_letter(token) for token in rows.values()), twos_in(1, want, when)
    return {colour: counts[colour] for colour in LETTER.values() if colour not in blocked and counts[colour] >= need(colour, two)}
