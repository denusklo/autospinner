"""Work order 173 (issue #167, 轉化): "the first N touched runes turn into the type of the start rune", the option `--convert=start:N` of the solver, around one move of the tools.

The rule (the owner, 2026-12-27, and the recorded moves of work order 131, docs/game/preset-teams.md): each of the first N MOVES of the finger turns the rune that it enters into the type of the START rune. The
start rune keeps its type and does not count; a rune that is entered again counts again; after N moves nothing turns; all of it is over before the first batch clears.

  still(frame, special)      which cells of the planning picture a turning touch may not enter: they go to the solver as `--no-turn-cell`. Every cell that is not surely a plain rune or a rune with the eye badge.
                             No recording shows what a turning touch does to a frozen, locked, shielded, enhanced or marked rune, or to one that the owner set
  counted(options, ...)      the second look at the finished plan, by code that is not the search (plan_replay.turned)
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
    gallery = turn.atlas()[:-6]   # (the last six have a Pandora skull)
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


def still(frame, special=()):
    """The cells of FRAME that no turning touch may enter, in the order of the board: the SPECIAL ones that the caller knows (marks, set cells), and each cell that `plain` does not name."""
    ok = plain(frame)
    return [(x, y) for y in range(5) for x in range(6) if (x, y) not in ok or (x, y) in set(map(tuple, special))]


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
