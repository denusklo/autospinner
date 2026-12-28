"""Work order 160 (issue #144): the runes that the OWNER set in the app, for ONE plan of ONE picture. Only rules, no device access.

The owner looks at the game, taps a cell in the app and says its rune type. The service calls `spin_one.run(folder, name, flags, owner_cells={(3, 1): ('h', True)})`: {(column, row): (letter of
w f g l d h, may the route touch the rune)}. For the time of the run `special_cells.OWNER_CELLS` is the same object (as STICKY_DECLARED), and PreTouch reads it when it is made; the service sets it
again for the check of the live frame.

THERE IS NO OTHER WAY IN: no option of spin.sh, turn.py or spin_one.py, no environment variable, no file. An agent at the PC must not be able to give a colour by a guess.

What the word of the owner is: the COLOUR of one rune on the planning capture. It replaces what the readers say about this cell, a colour too, and the solver gets the plain colour.
"Don't touch" (touch False): the route never starts on the cell, never passes it and never ends on it (--stop-cell and --no-end-cell, as for the sticky cells); `plan_problem` proves it on the
finished plan and PreTouch proves it again before the touch. The rune can still dissolve in a group.

What it is not:
  * a word about a MARK. A set cell that the route may touch carries no mark that a reader of the tools NAMES (MARKS); with "Don't touch" only the marks that say so there. No evidence: refused.
    A look that no reader names is no proof that nothing is there (review 161, High: a frozen Heart was read as `Dark+`, and the plan counted on it). So the picture of the whole rune must be one of the
    looks that are known as harmless, for any colour: plain, enhanced, weathered, also with a race badge (`look_of`). Every other look has the name `unclear`. A weathered one
    clears as its colour, and the route keeps out of it, also when the owner lets it be touched (issue #177, CRACKED).
  * a word about the BOARD. A selection prompt, fog, 淨化印記, a dark board and the outline of a shape stop before or in the solver as without a set cell; a black-and-white board and a dragon board
    with a cell that nothing reads are refused by `whole_board`, also with 30 set cells.
  * a word about ANOTHER cell. turn.ordinary judges the other cells as on a board with an ordinary rune in the place of each set one: a set cell counts on no side of its limits (its argument `owner`).
  * a word about ANOTHER capture. Before the touch the set cell must show the pixels of the planning capture, on every board (PreTouch._owner_pixels), and the readers must say nothing new about it.
"""
from collections import namedtuple
from pathlib import Path
import re

import numpy as np

NAMES = dict(w='Water', f='Fire', g='Wood', l='Light', d='Dark', h='Heart')
LETTER = {name: letter for letter, name in NAMES.items()}
RIM_PLAIN = 0.35   # the glass-shield rim score up to which a rim is no glass: the number of special_cells.POSITION_SHIELD_MAX (order 107). Work order 160, 61 recorded boards: 82 shielded cells 0.58 to 1.00
#                    (the 30 enhanced Hearts of gods-night/b/m51 have 0.58 to 0.61, and no other reader names their shield); 1,107 cells without a mark 0.07 to 0.28, 37 weathered 0.05 to 0.18, 32 with a
#                    skull 0.05 to 0.32. Three runes under the grid of 結界地型 have 0.38 to 0.47: refused too.

# What a reader of the tools can NAME on a cell, in the order of the texts: name -> (may a set cell carry it when the route does not touch it, why). At most 12 characters: the app shows the name.
MARKS = {
    'GO': (False, 'the route must start on it'),
    'END': (False, 'the route must end on it'),
    'frozen': (False, 'it never dissolves and blocks a line (user, 2026-12-12); a plan with its colour would count on it'),
    'iced': (False, 'the tools play it by themselves; no recorded board needs a set cell'),
    'ice': (False, 'a look of ice, or a bomb (the reader names both `#`): what a dissolving bomb does was never seen'),
    'shield': (False, 'the rule of the wave counts each shielded rune; a plain colour would hide it from that count'),
    'sticky': (False, 'its glow moves: 0 of 4 recorded cells had the same pixels on the capture before the touch'),
    'shot': (False, 'a touch stops the move, and no answer of the user exists for this state'),
    'shocked': (False, 'its light moves (0 of 15 recorded cells had the same pixels on the capture before the touch), and the enemy skill can ask for a later batch'),
    'glow': (False, 'a glow that no reader explains: a sticky rune, a shocked one, or an effect'),
    'no-entry': (False, 'its colour dissolves in no batch'),
    'lock': (False, 'a plan never clears a locked rune (owner, 2026-12-22)'),
    'thorn': (False, 'a rune in a sealed column does not match'),
    'curse': (False, 'clearing it is the harm'),
    'fire': (False, 'a rune on a burning position must not dissolve'),
    'briar': (False, 'the reader names each dark cell so: 0 of 65 recorded cells with this label were one (35 under a dialog, 30 of a black-and-white board)'),
    'hurricane': (False, 'its cell does not match and is no part of a route'),
    'dimmed': (False, 'a Light rune that is dimmed, as the orange no-entry sign does it (7 of 7 recorded signs): its colour would dissolve in no batch'),
    'unclear': (False, 'the rune has none of the looks that are known as harmless (plain, enhanced, weathered): each recorded frozen rune is far from all of them, and no other proof exists that it dissolves'),
    'skull': (True, 'the mark of Pandora is harmless (user): the rune plays as its colour; 86 of 87 recorded cells had the same pixels on the capture before the touch'),
    'brackets': (True, 'information only, the rune inside plays as its colour (user, 2026-12-12); they pulse, so few captures before the touch show the same pixels (2 of 24)'),
}
SIGNS = {'*': 'thorn', '&': 'curse', '$': 'fire', '!': 'briar', '%': 'no-entry', '#': 'ice', '~': 'ice'}   # the suffixes of the node reader (cellLabel of phone/autospin.js); `+` and `^` are judged in `named`
KINDS = {'frozen': 'frozen', 'iced': 'iced', 'unclear_ice': 'ice', 'blessed': 'shield', 'sticky': 'sticky', 'shot': 'shot'}   # the kinds of state_kinds.py
# The looks that are known as harmless: a rune that plays as its colour (the rules of the user; a weathered rune: his saved answer). fixtures/wo160/looks.png has one picture of each look and colour, without a
# badge (three rows, the columns w f g l d h). A rune is compared in three parts, each by the share of its pixels that differ by more than LOOK_DIFF levels from the nearest look:
#   the CORE, where no badge and no skull reaches: CORE_MAX;
#   the CORNER of a badge (upper right): CORNER_MAX, or the dark disc with a white sign of a race badge (a rule of the user: it plays as its colour), whatever the sign is;
#   the REST of the rune: REST_MAX.
# A skull lies in the rest and its flame reaches the corner; the yellow glow of the brackets lies around the core and touches it. They have their own names, and only the room that they were measured to need.
# Work order 160, the 1,830 cells of 61 recorded boards; 1,179 are harmless and carry no GO or END mark, and the nearest look has the true colour on each of them. 1,176 have at most 0.008 (core), 0.090 (corner)
# and 0.045 (rest). The other three are refused: two on the red board of 血浴地型 and one beside a GO mark. Not harmless: the core of the 32 frozen cells (six colours, a blue and white crystal or a pink one)
# 0.559 to 0.727, of a dimmed board 0.406, of a burning glow 0.143, of a clean rune beside a dialog 0.064; the corner with the coin of 淨化印記 0.349, with the medallion of a curse 0.727; the rest with a skull 0.432.
# The dark disc of a race badge: 0.40 to 0.61 of it is dark and 0.06 to 0.23 white (393 cells, three signs); the coin and the medallion have at most 0.14 dark.
# What it does not see: a foreign sign under these limits (a disc with a radius of about 4 pixels in the core, 7 in the rest, 8 in the corner of the 90 x 90 picture).
LOOKS, LOOK_DIFF = ('plain', 'enhanced', 'weathered'), 40
CORE_MAX, CORNER_MAX, REST_MAX = 0.03, 0.12, 0.06
CORE_WIDE = 3 * CORE_MAX   # the core with the glow of the brackets: the widest limit of a set cell (`named`), and the one of the last look at the route (`crossed`)
BADGE_DARK, BADGE_WHITE = 0.27, 0.03
_yy, _xx = np.mgrid[:90, :90]
_BADGE = np.hypot(_yy - 22, _xx - 73)
CORE = (np.hypot(_yy - 45, _xx - 45) <= 34) & (_xx <= 50) & (_yy <= 62)
CORNER = _BADGE <= 23
REST = (np.hypot(_yy - 45, _xx - 45) <= 40) & ~CORE & ~CORNER
_BOX = slice(9, 65), slice(9, 53)   # the core and the 2 pixels that a shift can reach
_KNOWN = []                          # [(look, letter, its picture)], read once
Shown = namedtuple('Shown', 'core look letter corner rest')   # `look_of` the picture of a cell: the nearest LOOK and LETTER, and what differs from it (CORNER 0.0: a race badge)
Look = namedtuple('Look', 'label marks')   # of one set cell on one capture: what the node reader calls it (`plain` for a rune that it does not flag) and the names of MARKS that the readers see


def checked(owner):
    """OWNER as it was given, or ValueError `owner_cell_board: ...` for anything that the service never sends. None and {}: no set cell."""
    if owner is None:
        return None
    if not isinstance(owner, dict) or len(owner) > 30:
        raise ValueError('owner_cell_board: the set cells are a dict of at most 30 cells')
    for cell, said in owner.items():
        if not (isinstance(cell, tuple) and len(cell) == 2 and all(type(v) is int for v in cell) and 0 <= cell[0] <= 5 and 0 <= cell[1] <= 4):
            raise ValueError(f'owner_cell_board: {cell!r} is no cell of the board (column 0 to 5, row 0 to 4)')
        if not (isinstance(said, tuple) and len(said) == 2 and isinstance(said[0], str) and said[0] in NAMES and type(said[1]) is bool):
            raise ValueError(f'owner_cell_board: {said!r} at {cell[0]},{cell[1]} is no rune type (one letter of w f g l d h) with True or False for the touch')
    return owner


def in_order(cells):
    return sorted(cells, key=lambda c: (c[1], c[0]))


def text(cells):
    return ' '.join(f'{x},{y}' for x, y in in_order(cells))


def colours(owner):
    return {cell: NAMES[letter] for cell, (letter, _) in (owner or {}).items()}


CRACKED = frozenset()   # issue #177: the set cells that are weathered on the planning capture of this move (special_cells.owner_look writes it)


def untouched(owner):
    """The set cells that the route must keep out of: those that the owner set so, and the weathered ones (CRACKED): a touch on a weathered rune stops the move, whatever he chose."""
    return in_order(cell for cell, (_, touch) in (owner or {}).items() if not touch or cell in CRACKED)


def line(owner):
    """The line of the plan log: `OWNER_CELLS=3,1:h 0,4:w!` (`!` = not touched). Without [TOS]: it is no word of the solver."""
    return 'OWNER_CELLS=' + ' '.join(f'{x},{y}:{owner[(x, y)][0]}' + ('' if owner[(x, y)][1] else '!') for x, y in in_order(owner))


# Issue #177: a WEATHERED rune (風化符石, the white crack over the symbol) stops the move at a touch, so no route may enter it (turn.sticky_marks, special_cells.PreTouch). Its picture stands still: 32 cells of six
# colours on 12 recorded boards have at most 0.0006 (core), 0.022 (corner) and 0.003 (rest) against the saved look of their colour. With a skull or a thorn on it the rest has 0.40 and more: such a rune is not named.
WEATHERED_CORE, WEATHERED_CORNER, WEATHERED_REST = 0.01, 0.04, 0.02


def weathered(frame):
    """{(x, y): colour name} of the runes of FRAME (540x1170) that are weathered and carry no other mark: the picture is the saved weathered look of that colour."""
    import marks
    board, out = marks.board(frame), {}
    if not _KNOWN:
        look_of(marks.cell_of(board, 0, 0))   # reads the saved looks
    small = np.stack([picture[_BOX][::4, ::4] for _, _, picture in _KNOWN]).astype(np.int16)
    for y in range(5):
        for x in range(6):
            tile = marks.cell_of(board, x, y)
            if _KNOWN[int(np.abs(small - tile[_BOX][::4, ::4]).mean(axis=(1, 2, 3)).argmin())][0] != 'weathered':
                continue
            shown = look_of(tile)
            if shown.look == 'weathered' and shown.core <= WEATHERED_CORE and shown.corner <= WEATHERED_CORNER and shown.rest <= WEATHERED_REST:
                out[(x, y)] = NAMES[shown.letter]
    return out


def cracked(frame, cells):
    """The ones of CELLS, runes that the owner set, that are weathered on FRAME (540x1170): their nearest look is the weathered one, however far it is (issue #206, L2). `named` accepts more difference than
    `weathered` does, and a set rune between the two limits stayed open for the route. A cell that `named` refuses stops the board anyway."""
    import marks
    board = marks.board(frame)
    return frozenset(cell for cell in cells if look_of(marks.cell_of(board, *cell)).look == 'weathered')


def crossed(frame, route):
    """{cell: colour name} of the cells of ROUTE that show a weathered rune on FRAME (540x1170), for the last look before the touch (review of the join, B-M1): the game can crack a rune after the plan, and on a board
    with a light that moves (shocked runes) the comparison of the two captures allows many changed pixels in each cell. `weathered` wants nearly the saved picture, so a small spot on such a rune took its name away. Here the CORE decides, where the crack is and where no badge and no skull
    reaches, with the widest limit of a set cell (CORE_WIDE); a nearest look that is farther away names nothing. Measured on 1,488 recorded captures before a touch (44,640 cells): the 36 weathered runes have 0.005 at
    most, three of them with a skull, and none lies on a route; the nearest other rune has 0.138 (with 1,296 planning pictures), and without a limit 357 cells of the routes would stop."""
    import marks
    board, out = marks.board(frame), {}
    for cell in dict.fromkeys(map(tuple, route)):
        core, (look, letter, _) = nearest(marks.cell_of(board, *cell))
        if look == 'weathered' and core <= CORE_WIDE:
            out[cell] = NAMES[letter]
    return out


def nearest(tile):
    """(how far, (look, letter, picture)): the harmless look that the CORE of the 90x90 picture TILE is nearest to, after the best shift of up to 2 pixels (turn.cell_difference, the comparison of the cell check)."""
    import cv2
    import turn
    if tile.shape != (90, 90, 3):
        raise ValueError(f'Expected the 90x90 picture of a cell, not {tile.shape}.')
    if not _KNOWN:
        strip = cv2.imread(str(Path(__file__).resolve().parent / 'fixtures' / 'wo160' / 'looks.png'))
        if strip is None or strip.shape != (90 * len(LOOKS), 90 * len(NAMES), 3):
            raise ValueError('fixtures/wo160/looks.png (the looks that are known as harmless) cannot be read')
        _KNOWN.extend((look, letter, strip[90 * row:90 * row + 90, 90 * column:90 * column + 90]) for row, look in enumerate(LOOKS) for column, letter in enumerate(NAMES))
    box, best = tile[_BOX], None
    for one in sorted(_KNOWN, key=lambda one: float(np.abs(box[::4, ::4].astype(int) - one[2][_BOX][::4, ::4]).mean())):
        share = float((turn.cell_difference(box, one[2][_BOX])[CORE[_BOX]] > LOOK_DIFF).mean())
        if best is None or share < best[0]:
            best = share, one
        if share <= 0.02:
            break
    return best


def look_of(tile):
    """Shown of the 90x90 picture TILE of a cell: the harmless look that it is `nearest` to, and how far each part of the rune is from it. `named` judges the numbers."""
    import cv2
    import turn
    core, (look, letter, example) = nearest(tile)
    far, hsv = turn.cell_difference(tile, example) > LOOK_DIFF, cv2.cvtColor(tile, cv2.COLOR_BGR2HSV)[_BADGE <= 18]
    badge = float((hsv[:, 2] < 70).mean()) >= BADGE_DARK and float(((hsv[:, 2] > 200) & (hsv[:, 1] < 60)).mean()) >= BADGE_WHITE
    return Shown(core, look, letter, 0.0 if badge else float(far[CORNER].mean()), float(far[REST].mean()))


def dimmed(frame, cell):
    """True when the LIGHT rune at CELL is dimmed: the value of its disc is below marks.CLEAN_V (170; work order 127, marks.sign_over). The orange no-entry sign does that. marks.find_noentry
    reads the sign itself since issue #177 (`no-entry`); under another mark, or on a board with few bright runes, it does not. Measured: 7 signed cells 135 to 146 (gods-night/b c44-after.png and m144); without the sign, on 61 recorded boards: 129 plain Light runes 182 to 203, 56 enhanced
    225 to 244, 3 weathered 188, 6 under a grid 188 to 199, one under the red tint of 血浴地型 has 174. Below the limit too, but with another name first (`named`): a burning position 163, a dim board 150 to 160 (all with a shield), a sealed column 109 to 133.
    For Light only: clean runes of another colour have other values (Wood 168 to 181)."""
    import marks
    return marks.disc_stats(frame, *cell)[2] < marks.CLEAN_V


def named(cell, label, *, found, seen, rim, look, badge='', enhanced=(), shocked=(), lightning=(), dim=()):
    """The names of MARKS that the readers see on CELL, the most telling first. LABEL: the node reader's word for the cell, or '' for a plain rune. FOUND: marks.analyse; SEEN: state_kinds.recognise;
    RIM: the glass-shield rim score of the cell; LOOK: `look_of` its picture; BADGE: why the badge reader does not take the cell ('' when it does or sees no badge); ENHANCED: the cells whose glow is a confirmed enhanced rune (the
    enhanced look plays as its colour, a rule of the user: no mark); SHOCKED, LIGHTNING: marks.find_shocked and marks.halo_cells; DIM: the Light runes that `dimmed` names."""
    kinds = seen.cells.get(cell, [])
    out = {KINDS[s.state] for s in kinds if s.confident and s.state in KINDS}
    out |= {name for name, there in (('GO', cell == found.go), ('END', cell == found.end), ('skull', cell in found.skulls or 'Pandora skull' in badge), ('no-entry', cell in found.noentry),
                                     ('lock', cell in found.locked), ('brackets', cell in found.position)) if there}
    if 'GO tag' in badge:
        out.add('GO')
    if 'END mark' in badge:   # with real sparks (special_cells._looks leaves the red glow of a Heart out), also when marks.analyse finds no END on this cell
        out.add('END')
    if rim > RIM_PLAIN:   # also without a label: the node reader calls an enhanced Heart under glass a plain Heart (gods-night/b/m51)
        out.add('shield')
    if cell in shocked or (label and cell in lightning):
        out.add('shocked')
    elif cell in lightning or any(not s.confident for s in kinds):
        # a reader sees something and is not sure what: lightning over a rune without a flag, or the haze of a sticky rune whose look is new (the only unsure kind of state_kinds). The rules for the other
        # cells pass over both; the word of the owner is no evidence for them. 61 recorded boards: no such cell, but 14 frozen ones, which have their own name
        out.add('glow')
    if label == 'Hurricane':
        out.add('hurricane')
    elif label.startswith('Shock?'):
        out.add('shocked')
    elif not label.startswith('Badge?'):
        signs = set(re.sub(r'[A-Za-z?]', '', label))
        out |= {SIGNS[s] for s in signs if s in SIGNS}
        if '^' in signs and cell not in enhanced and not out & {'GO', 'shield'}:
            out.add('glow')
    if 'glow or overlay' in badge:
        out.add('glow')
    if 'frozen' in out:   # the full crystal looks white and blue to every other test
        out -= {'ice', 'shocked', 'glow'}
    if cell in dim and not out:   # another mark dims a rune too, and has its own name
        out.add('dimmed')
    # Nobody named a mark that refuses the cell: then the whole picture of the rune must be a known harmless look, but for the room of a skull or of the brackets. And a `+` without a name, the colour of a
    # shield signature on a rim that is no glass, is a reader that is not sure: only the weathered look explains it (14 recorded cells)
    skull, brackets = 'skull' in out, 'brackets' in out
    strange = (look.core > (CORE_WIDE if brackets else CORE_MAX) or (look.corner > CORNER_MAX * (2 if skull else 1) and not brackets) or (look.rest > REST_MAX and not (skull or brackets)))
    if (strange and not out - {'skull', 'brackets'}) or ('+' in label and look.look != 'weathered' and not out):
        out.add('unclear')
    return tuple(name for name in MARKS if name in out)


def refusal(owner, looks):
    """`owner_cell_mark:C,R NAME; C,R NAME: why` when a set cell of OWNER carries a mark that its word does not cover (LOOKS {cell: Look}), else None. Two marks on one cell: no recorded board, refused."""
    bad = [cell for cell in in_order(owner) if looks[cell].marks and (owner[cell][1] or len(looks[cell].marks) > 1 or not MARKS[looks[cell].marks[0]][0])]
    if not bad:
        return None
    names = [name for name in MARKS if any(name in looks[cell].marks for cell in bad)]
    return ('owner_cell_mark:' + '; '.join(f'{x},{y} {" and ".join(looks[x, y].marks)}' for x, y in bad) + ': the readers see a mark on a rune that the owner set. His word names the colour of a rune, not a mark. '
            + '; '.join(f'{name}: {"taken only when the route does not touch it" if MARKS[name][0] else "not taken"} ({MARKS[name][1]})' for name in names))


def whole_board(frame, owner):
    """`owner_cell_mark:C,R NAME ...` for a board that no set cell opens, also not 30 of them: a black-and-white board, a board of dragon badges with a cell that nothing reads, and a board under the
    green grid. Else None."""
    import marks
    import symbol_runes
    first = text(in_order(owner)[:1])
    if symbol_runes.monochrome_board(frame) is not None:
        return f'owner_cell_mark:{first} black-white: a black-and-white board (幽閉空間). The word of the owner names single runes, it opens no such board'
    if 'grid' in marks.find_overlays(frame):   # where the grid is faint the rune below still has its known look (7 of the 30 cells of the one recorded board)
        return f'owner_cell_mark:{first} grid: the green grid (結界地型) lies over the whole board. No board with a rune that the owner set under it was recorded'
    glow = symbol_runes.dragon_board(frame)
    unread = [cell for cell, (name, _) in (glow or {}).items() if name is None]
    if unread:
        return f'owner_cell_mark:{first} dragon: a board of dragon badges, and no reading of the symbol or the hue for {len(unread)} of its runes ({text(unread)}). The word of the owner opens no such board'
    return None


def without(marked, owner):
    """The turn.mark_info result MARKED (or None) without the colours that the readers gave to the set cells: the plan plays these cells as the owner says. Everything else stays."""
    if not marked or not owner:
        return marked
    return dict(marked, **{key: {c: n for c, n in marked[key].items() if c not in owner} for key in ('exempt', 'plain') if key in marked})


def plan_problem(owner, labels, path):
    """`owner_cell_board:C,R ...` when the finished plan (LABELS: its 30 colour names, PATH: its cells) does not play a set cell as the owner's colour or enters one that it must not touch, else None."""
    steps, closed = {tuple(p) for p in path}, untouched(owner)
    for cell in in_order(owner):
        letter, _ = owner[cell]
        x, y = cell
        if labels[y * 6 + x] != NAMES[letter]:
            return f'owner_cell_board:{x},{y} the plan plays {labels[y * 6 + x]} there, the owner set {NAMES[letter]}'
        if cell in closed and cell in steps:
            return f'owner_cell_board:{x},{y} the route enters a rune that the owner set as not to be touched, or a weathered one'
    return None


def log_lines(owner, looks, plain):
    """One line for each set cell for actions.log, with what the PC read there. LOOKS {cell: Look}; PLAIN {cell: the label of the node reader, or None}."""
    out = []
    for cell in in_order(owner):
        letter, touch = owner[cell]
        look = looks[cell]
        read = plain.get(cell) or look.label if look.label == 'plain' else look.label + (' (not sure)' if look.label in NAMES.values() else '')   # a colour that is far from every known one is flagged too
        out.append(f'OWNER_CELL {cell[0]},{cell[1]} {NAMES[letter]}{"" if touch and cell not in CRACKED else " (not touched)" if not touch else " (weathered: not touched)"}: set by the owner in the app, for this plan only; the PC reads {read}'
                   + (f', marks: {", ".join(look.marks)}' if look.marks else ''))
    return out
