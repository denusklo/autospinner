"""Work order 173 (issue #167, 轉化): "the first N touched runes turn into the type of the start rune", the option `--convert=start:N` of the solver, around one move of the tools.

The rule (the owner, 2026-12-27, and the recorded moves of work order 131, docs/game/preset-teams.md): each of the first N MOVES of the finger turns the rune that it enters into the type of the START rune. The
start rune keeps its type and does not count; a rune that is entered again counts again; after N moves nothing turns; all of it is over before the first batch clears.

  still(frame, special)      which cells of the planning picture a turning touch may not enter: they go to the solver as `--no-turn-cell`. Every cell that is not surely a plain rune or a rune with the eye badge.
                             No recording shows what a turning touch does to a frozen, locked, shielded, enhanced or marked rune, or to one that the owner set
  counted(options, ...)      the second look at the finished plan, by code that is not the search (plan_replay.turned)
  cut_short(text, rows)      after a move, with turned runes or without: is the board the one of a shorter route? (issue #170, 黏腐之軌)
  compare(before, ...)       after the move: which number of turned runes gives the board that the game shows: N, N-1 or N+1. A card can count otherwise than the owner thinks, and this line of the log shows it. One
                             line is no proof (new runes fall in, and nobody knows them): three lines for one number and none for another are
"""
import re

import numpy as np

import drag
import plan_replay
import special_cells
import turn

FLAG = '--convert='


def asked(options):
    """N of `--convert=start:N` in OPTIONS, or 0. Two of them, or another form, is a ValueError: no other conversion goes through the tools."""
    given = [o.partition('=')[2] for o in options if o.partition('=')[0] == '--convert']
    if not given:
        return 0
    if len(given) > 1 or not re.fullmatch(r'start:[1-9][0-9]?', given[0]):
        raise ValueError('Use --convert=start:N once, N from 1 to 99: the first N touched runes turn into the type of the start rune.')
    return int(given[0].partition(':')[2])


def plain(frame):
    """{(x, y): colour name} of the runes of FRAME that a turning touch may enter: a cell that IS a saved plain rune (the limits of rule a of turn.ordinary, with the nearest saved rune of any colour and never one
    with a skull), or one with the eye badge whose colour the reader names (the recorded moves start on such runes and turn them)."""
    board, names = drag.board(frame), turn.NAMES
    saved = turn.atlas()   # (the last six are the runes with a Pandora skull, and one cell of the boards before them is the same picture: rune 53)
    gallery = [(name, cell) for name, cell in saved[:-6] if not any(np.array_equal(cell, skull) for _, skull in saved[-6:])]
    small = [np.asarray(_small(cell)) for _, cell in gallery]
    out = {}
    for i, cell in enumerate(turn.tiles(board)):
        here = _small(cell)
        name = gallery[min(range(len(gallery)), key=lambda n: int(np.abs(here - small[n]).sum()))][0]
        if turn.tolerant_cell_match(cell, name, gallery, bottom=i >= 24):
            out[i % 6, i // 6] = name
    for cell, letter in special_cells.badges_of(turn.embed_board(board)).accepted.items():
        out[tuple(cell)] = names[letter]
    return out


def _small(cell):
    import cv2
    return cv2.resize(cell, (18, 18), interpolation=cv2.INTER_AREA).astype(np.int16)


def still(frame, special=(), colours=''):
    """The cells of FRAME that no turning touch may enter, in the order of the board: the SPECIAL ones that the caller knows (marks, set cells), and each cell that `plain` does not name. COLOURS: and each rune of these
    colours (letters): the ones that the wave keeps under the green grid, where the solver is asked for the first batch only and does not know that these runes have to stay (spin_one.keep_first_batch)."""
    ok, special = plain(frame), set(map(tuple, special))
    return [(x, y) for y in range(5) for x in range(6) if (x, y) not in ok or (x, y) in special or turn.LETTER[ok[x, y]] in colours]


def flag(cells):
    """The option of the solver for the CELLS of `still`; [] for none."""
    return ['--no-turn-cell=' + '+'.join(f'{x},{y}' for x, y in cells)] if cells else []


def _letters(options, *names):
    return plan_replay.letters(','.join(o.partition('=')[2] for o in options if o.partition('=')[0] in names))


def counted(options, text, cells, keep=''):
    """The finished plan of the log TEXT, looked at again by code that is not the solver (plan_replay.turned): the runes that turn, the board that the finger leaves, and what clears on it. CELLS: those of `still`.
    KEEP: the colours that the wave keeps (under the green grid the solver was asked for the first batch only, so they are not in OPTIONS). A difference is a Stop before any touch."""
    number = asked(options)
    if not number and not plan_replay.turns(text):
        return
    when = [o.partition('=')[2] for o in options if o.startswith('--2-match-when=')]
    problem = plan_replay.turned(text, number, _letters(options, '--2-match'), *(when or ['all']), keep=keep or _letters(options, '--keep'), every=_letters(options, '--clear-all'), no_touch=cells)
    if problem:
        raise turn.Stop(f'turned_count: the runes that turn are counted in two ways, and they differ: {problem}')


def looked_at(options, path, accepted):
    """The last look at the pictures of the runes that turn: a cell of the turning part of PATH that turn.ordinary took by a saved answer, as an enhanced rune or as one with a skull (its lines ACCEPTED, rules b, c and e)
    is no plain rune. `still` keeps the search out of such a cell, so this is the second guard behind it: a Stop."""
    number = asked(options)
    marked = {tuple(map(int, m[1].split(','))) for m in (re.match(r'cell (\d,\d) .* accepted by rule [bce] ', line) for line in accepted) if m}
    bad = [cell for cell in path[:number + 1] if tuple(cell) in marked] if number else []
    if bad:
        raise turn.Stop('turned_mark:' + ' '.join(f'{x},{y}' for x, y in dict.fromkeys(map(tuple, bad))) + ': a rune that turns, or the start rune, is not a plain one on the picture')


# ---- after the move ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
def _settled(board, two, when, still, dead, arrive, last=None):
    """BOARD ({cell: letter}) played to its last batch, with the runes that ARRIVE(column, n) gives for the empty cells (n = 0: the first one that falls into the column). DEAD: the colours that never clear. LAST: no
    batch clears after so many (the green grid: 1). None when it does not come to rest."""
    board, fell = dict(board), [0] * 6
    for batch in range(1, 40):
        lines = {cell: plan_replay.FROZEN if rune in dead else rune for cell, rune in board.items()} if dead else board
        cells = plan_replay.in_line(lines, plan_replay.twos_in(batch, two, when), still) if last is None or batch <= last else set()
        if not cells:
            return board
        board = plan_replay.fallen(board, cells)
        for x in range(6):
            for y in range(4, -1, -1):
                if (x, y) not in board:
                    board[x, y] = arrive(x, fell[x])
                    fell[x] += 1
    return None


def _explained(after, seen, play):
    """(how many of the runes that stay are in place, how many stay, the runes that fell in and cleared (0 or 1) that make the whole board SEEN, or None, the board with `.` for each new rune). AFTER: the board that the
    finger leaves. SEEN: {cell: letter or None (not read)}. PLAY(board, arrive): `_settled` with the rules of the wave. A new rune that is still there is read from SEEN: nobody knows it before."""
    def attempt(extra):
        keys = []
        def unknown(x, n):
            keys.append((x, n))
            return extra.get((x, n), f'?{x}{n}')
        rest = play(after, unknown)
        if rest is None:
            return keys, None, False
        new = {rune: cell for cell, rune in rest.items() if rune[0] == '?'}
        same = all(seen[cell] in (None, rune) for cell, rune in rest.items() if rune[0] != '?')
        if same and new:   # the new runes as SEEN has them must clear nothing on their way either
            again = play(after, lambda x, n: extra.get((x, n)) or seen.get(new.get(f'?{x}{n}')) or f'?{x}{n}')
            same = again is not None and all(seen[cell] in (None, rune) or rune[0] == '?' for cell, rune in again.items())
        return keys, rest, same
    keys, rest, same = attempt({})
    stay = [cell for cell, rune in (rest or {}).items() if rune[0] != '?' and seen[cell] is not None]
    here = sum(seen[cell] == rest[cell] for cell in stay)
    board = '/'.join(''.join('.' if rest is None or rest[x, y][0] == '?' else rest[x, y] for x in range(6)) for y in range(5))
    fell = 0 if same else next((1 for key in dict.fromkeys(keys) for letter in 'wfgldh' if attempt({key: letter})[2]), None)
    return here, len(stay), fell, board


def landed(before, path, seen, two='', when='all', still=(), dead='', last=None):
    """`_explained` for the plan of a move in which nothing turns (work order 177, shape_groups.py): is SEEN, the board at rest, the one that PATH leaves on BEFORE?"""
    return _explained(plan_replay.moved(before, path), seen, lambda board, arrive: _settled(board, two, when, still, dead, arrive, last))


ENOUGH = 12   # so many runes that stay, for a word about a shorter route. Recorded: 3 of 511 moves without such a skill have the line, and each of the three boards fits a shorter route rune by rune (12, 12 and 15)


def cut_short(text, rows, grid=False):
    """Issue #170: one sentence when ROWS, the board at rest after the move of the plan log TEXT (five texts of six letters, `?`: a rune that nobody read), is not the one of the whole route, and it is the one of a shorter
    route. Then the game ended the move early: the second touch of a rune under 黏腐之軌, or the end of the move time. No mark on the board says it. None: the whole route fits (also with one new rune that cleared on
    its way), no shorter one does, or the log cannot be read again. GRID: only the first batch clears."""
    plan = plan_replay.played(text)
    if plan is None:
        return None
    before, path, still_columns, dead = plan
    seen, number = {(x, y): None if rows[y][x] == '?' else rows[y][x] for y in range(5) for x in range(6)}, plan_replay.turns(text)

    def fit(steps):
        return _explained(plan_replay.moved(before, path[:steps + 1], number), seen, lambda board, arrive: _settled(board, plan_replay.twos(text), plan_replay.kind(text), still_columns, dead, arrive, 1 if grid else None))
    steps = len(path) - 1
    here, stay, fell, _ = fit(steps)
    short = [] if fell is not None else [(n, found[1]) for n in range(1, steps) for found in [fit(n)] if found[2] == 0 and found[1] >= ENOUGH]
    if not short:
        return None
    again, most = next((n for n in range(1, steps + 1) if path[n] in path[:n]), None), max(count for _, count in short)
    first, last = min(n for n, _ in short), max(n for n, _ in short)
    return (f'the board is not the one of the whole route ({steps} steps, {here} of {stay} runes that stay are in place), it is the one of its first {first if first == last else f"{first} to {last}"} steps ({most} of {most}): the move ended early'
            + (f'. Step {again} is the first one that entered a cell a second time: 黏腐之軌 ends a move there' if again is not None and first <= again <= last + 1 else ''))


def compare(before, path, number, seen, two='', when='all', still=(), dead='', last=None):
    """Which number of turned runes gives the board SEEN that the game shows after the move ({(x, y): letter, or None for a rune that was not read})? BEFORE: the board of the plan, PATH: the route, NUMBER: N of the
    rule. {count: `_explained`} for N - 1, N and N + 1, and one sentence: the board fits N and not the two others, it fits another number and not N, or this move does not say it. It is what this board fits, and no
    proof of the rule: when the card turned one rune less or more, 3.4% of the played games still fitted N alone (review 173, L1). TWO, WHEN, STILL, DEAD, LAST: 2消, the columns and the colours that never clear,
    the grid."""
    play = lambda board, arrive: _settled(board, two, when, still, dead, arrive, last)   # noqa: E731
    found = {count: _explained(plan_replay.moved(before, path, count), seen, play) for count in (number - 1, number, number + 1)}
    # The numbers that give the board as it is, and those that give it when ONE new rune cleared on its way. The second kind can fit by chance: beside one of the first kind it says nothing, and it never speaks
    # against N.
    whole, helped = ([count for count, (_, _, fell, _) in found.items() if fell == new] for new in (0, 1))
    words, one = lambda counts: ' or '.join(map(str, counts)), 'when one new rune cleared on its way'   # noqa: E731
    others = words([count for count in found if count != number])
    if len(path) - 1 < number:
        said = f'not decided: the route has only {len(path) - 1} moves'
    elif whole == [number]:
        said = f'the board fits {number} turned runes, and not {others}'
    elif number in whole:
        said = f'not decided: {words(whole)} turned runes give this board'
    elif whole:
        said = f'the board does NOT fit {number} turned runes: it fits {words(whole)}'
    elif helped == [number]:
        said = f'the board fits {number} turned runes, and not {others}, {one}'
    elif helped:
        said = f'not decided: {words(helped)} turned runes give this board, {one}'
    else:
        said = 'not decided: more than one new rune cleared on its way, or the finger went another way, or the card counts otherwise'
    return found, said


def line(found, said, seen):
    """One line for the log: what `compare` says, the board that was read, and the board of each number (`.`: a new rune, `?`: not read)."""
    read = '/'.join(''.join(seen[x, y] or '?' for x in range(6)) for y in range(5))
    return f'{said} | read {read} | ' + ' | '.join(f'{count} turned: {here} of {stay} runes that stay are in place, {board}' for count, (here, stay, _, board) in found.items())


def read(frame):
    """{(x, y): letter, or None} of the board on FRAME: the runes that the reader of the tools names without a mark, and those with the eye badge. A cell with any other mark is None: nobody reads it here."""
    marked = {(x, y) for x, y, _ in special_cells.inspect(frame) or ()}
    names = {cell: turn.LETTER.get(label) for cell, label in special_cells.plain_labels(frame).items() if cell not in marked}
    return {(x, y): special_cells.badges_of(frame).accepted.get((x, y)) or names.get((x, y)) for y in range(5) for x in range(6)}


def after_move(text, frame, grid=False):
    """After a move with turned runes: the line for the log (`compare`), from the plan log TEXT and FRAME, the picture of the board at rest. None without turned runes, or when one of the two cannot be read. The
    settled board also holds what the enemy did to it, so a cell that differs can have that reason too: the numbers of the line say how many. GRID (issue #202, as shape_groups.landing): the plan is one for the
    green grid, so only its first batch clears, also when FRAME does not show the grid (the owner had said that it is there)."""
    number, plan = plan_replay.turns(text), plan_replay.played(text)
    if not number or plan is None:
        return None
    import spin_one   # (it imports this module)
    try:
        clean, shown = spin_one.take_grid(frame)
        seen = read(clean)
    except (turn.Stop, special_cells.Refused):
        return None
    if sum(letter is not None for letter in seen.values()) < 20:
        return None   # (a shape on the board, or a board full of marks: too little to say something)
    before, path, still_columns, dead = plan
    return line(*compare(before, path, number, seen, plan_replay.twos(text), plan_replay.kind(text), still_columns, dead, last=1 if shown or grid else None), seen)
