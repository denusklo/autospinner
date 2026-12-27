"""Work order 161 (issue #144): the board pane of the app. What the service says about each rune of a planning frame, the runes that the owner sets, and what the PC remembers of them.

The frozen text is PROTOCOL.md, "The board pane". Five parts, each used by core.py in one line or two:
  the reading   `look`: five rows of colours and one word for each mark, from what the readers of the tools said about this frame in this plan (`Notes`). No reader runs for the pane alone
  the set       `cells_of`: the field `cells` of a plan request. The set goes to spin_one.run (`owner_cells`) for ONE plan of ONE frame and its Go: the only way in
  the square    `square`: the lamp of the pane on a picture. The app looks for it on each picture (Lamp.RULES of HiddenFrames.kt), and the service looks for it too
  the records   `write`: after a GO for a plan with set cells, one provisional record of the source `app` for each set cell that the PC did not read so by itself
  the memory    `Known`: for a cell without a colour of the PC, the one colour of every saved crop that looks like it: a proposal, never more

Nothing here opens anything at the check before the touch: the reading, the records and the memory change no plan, and the entry `app` of judge-policy.json stays closed. The confirm of a record is the
act of the owner on the PC; no file of the service does it for him.

    python bridge/board_pane.py --square [FOLDER ...]      how near does any recorded frame come to the square (default: every raw frame below phone/screenshots of the main folder)
"""
import argparse
from collections import Counter, namedtuple
import contextlib
from functools import wraps
from hashlib import sha256
import io
import os
from pathlib import Path
import re
import sys
import time

if __name__ == '__main__':   # the table: the service sets the import path of the tools before it loads this file
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import seam  # noqa: F401

import cv2
import grid_board
import marks
import numpy as np
import owner_cells
import special_cells
import state_kinds
import turn

COLUMNS, ROWS, CELL, TOP = 6, 5, 90, 620   # the board on the 540x1170 frame
BOARD = [(x, y) for y in range(ROWS) for x in range(COLUMNS)]   # the order of the board
LETTERS = 'wfgldh'
BASES = dict(w='water', f='fire', g='wood', l='light', d='dark', h='heart')   # the names of the answer store
UNNAMED = '?'


def text_of(cell):
    return f'{cell[0]},{cell[1]}'


# ---- the set of the owner --------------------------------------------------------------------------------------------------------------
def cells_of(body):
    """{(column, row): (letter, touch)} of the field `cells` of a plan request, in the order of the board. {}: no set cell (no field, or an empty list). ValueError (status 400) for everything that the
    protocol does not name: another form, an unknown letter, a cell two times, or set cells without `frame` (a new picture: the owner has not seen what the PC reads on it)."""
    given = body.get('cells')
    if given is None:
        return {}
    if not isinstance(given, list) or len(given) > len(BOARD):
        raise ValueError(f'cells: a list of at most {len(BOARD)} entries')
    out = {}
    for entry in given:
        if not isinstance(entry, dict) or set(entry) != {'cell', 'base', 'touch'}:
            raise ValueError('cells: each entry is {"cell": "3,1", "base": "h", "touch": true}')
        cell, base, touch = entry['cell'], entry['base'], entry['touch']
        if not isinstance(cell, str) or not re.fullmatch(r'[0-5],[0-4]', cell, re.A):
            raise ValueError('cells: cell is column,row (0 to 5, 0 to 4)')
        if not isinstance(base, str) or len(base) != 1 or base not in LETTERS:
            raise ValueError('cells: base is one of ' + ' '.join(LETTERS))
        if type(touch) is not bool:
            raise ValueError('cells: touch is true or false')
        at = int(cell[0]), int(cell[2])
        if at in out:
            raise ValueError(f'cells: {cell} is there two times')
        out[at] = base, touch
    if out and body.get('frame') is None:
        raise ValueError('cells: only with `frame`, the ID of the picture that the cells were set on')
    return {cell: out[cell] for cell in BOARD if cell in out}


def echo(cells):
    """`reading.cells`: the set as this answer counted it, in the order of the board."""
    return [dict(cell=text_of(cell), base=letter, touch=touch) for cell, (letter, touch) in cells.items()]


def warning(cells):
    """The line of `warnings` of a plan with set cells: [] without one."""
    names = {letter: turn.NAMES[letter] for letter in LETTERS}
    return ['Your runes: ' + '; '.join(f'{text_of(cell)} {names[letter]}{"" if touch else " (not touched)"}' for cell, (letter, touch) in cells.items()) + '.'] if cells else []


# ---- the square of the pane ------------------------------------------------------------------------------------------------------------
# Lamp.RULES, Lamp.SIZE, Lamp.COLOR and Lamp.NEAR of android/.../ui/HiddenFrames.kt, in pixels of the screen (1080x2340). test_board_pane.py reads the Kotlin file and compares.
SQUARE, SIZE, NEAR = (8, 1204), 24, 60


def points(corner):
    """The four points of Lamp.points, as (row, column) on the frame, for a square with its upper left CORNER there on the screen."""
    return tuple((y // 2, x // 2) for y in (corner[1] + SIZE // 4, corner[1] + 3 * SIZE // 4) for x in (corner[0] + SIZE // 4, corner[0] + 3 * SIZE // 4))


POINTS = points(SQUARE)


def square(frame, where=POINTS):
    """True when the 540x1170 FRAME (BGR) shows the square of the pane (or of the panel of the rules, which has the same one): all four points of Lamp.points inside NEAR levels of FF00FF in each channel.
    The game stays visible below the marks of the pane, so a picture of it would read as a board. WHERE: the points of another square (plan_result.py)."""
    return all(blue > 255 - NEAR and green < NEAR and red > 255 - NEAR for blue, green, red in (frame[at].tolist() for at in where))


def distances(frame, where=POINTS):
    """How far each of the four points is from the colour of the square, in its worst channel: 0 is the square itself, and `square` is true when each one is below NEAR."""
    return tuple(max(255 - blue, green, 255 - red) for blue, green, red in (frame[at].tolist() for at in where))


# ---- the reading: what the tools said about the frame ----------------------------------------------------------------------------------
# The words for the screen of the phone (12 characters at most): word -> the label of the tools that it stands for. The names of the marks are those of the tools (owner_cells.MARKS, work order 160): they
# decide with the same name if a set cell is taken, so a cell with one of these words is refused with `owner_cell_mark` when the owner sets it as a rune to touch. After such a stop each refused cell has the
# name of the stop (`said`): one mark is seen only when the colour is known (`dimmed`). The first line that fits is the word of a cell: the board, then the mark, then a look that is no mark.
BOARD_WORDS = {'fog': 'Fog (the reader of the board, state_kinds: fogged)', 'purify': 'PurifyMark (the same two: purify_mark)',
               'black-white': 'owner_cells.whole_board: a black-and-white board, on which the tools take no set cell', 'dragon': 'owner_cells.whole_board: the same for a board of dragon badges with a rune that nothing reads',
               'outline': 'spin_one.owner_planned: the same for the outline of a shape that the team ignores (only after such a stop: `said`)',
               'grid': 'owner_cells.whole_board: the same for the green grid (only after such a stop: a plan stops before it, spin_one.take_grid, and the pane reads the picture without the grid)'}
LOOK_WORDS = {'badge': 'Badge?A/B: an eye badge whose colour the reader of the board is not sure of', 'enhanced': 'turn.enhanced_marks: a glow that is a confirmed enhanced rune (its colour is in `rows`)'}
WORDS = {**BOARD_WORDS, **{name: f'owner_cells.MARKS: {why}' for name, (_, why) in owner_cells.MARKS.items()}, **LOOK_WORDS}
DARK = 'Dim'   # the label of each cell of a darkened board (a dialog, a fade): the PC reads no rune there, so there is no reading

Look = namedtuple('Look', 'rows marks closed', defaults=(False,))   # rows: five texts of six letters (or `?`); marks: {(column, row): word}; closed: the tools take no set cell on this board (the green grid, `whole_board`)


class Notes:
    """What the tools read of the planning frame in the plan that runs now: the first answer of each reader of NOTED, with the picture that it was asked about. In a plan the first one is always about the
    planning frame; `of` compares the pictures all the same. Nothing is read for the pane."""
    NOTED = ((grid_board, 'look'), (special_cells, 'remember_badges'), (state_kinds, 'recognise'), (turn, 'enhanced_marks'), (turn, 'skull_marks'), (turn, 'shield_marks'), (turn, 'info_marks'), (turn, 'mark_info'))

    def __init__(self):
        self.said = {}

    def install(self, put):
        """PUT(owner, name, value) replaces an attribute (seam.Seam._set, which also takes it back)."""
        for owner, name in self.NOTED:
            put(owner, name, self._noted(name, getattr(owner, name)))

    def _noted(self, name, real):
        @wraps(real)
        def reader(frame, *args, **kw):
            out = real(frame, *args, **kw)
            self.said.setdefault(name, (frame, args, out))
            return out
        return reader

    def clear(self):
        self.said = {}

    def of(self, name, frame):
        """(arguments behind the picture, answer) of the reader NAME about FRAME in this plan, or None."""
        said = self.said.get(name)
        return said[1:] if said and (said[0] is frame or np.array_equal(said[0], frame)) else None


def labels_of(text):
    """[(label, sure)] of the 30 cells in the TEXT of a run of phone/autospin.js with --inspect-cells --cell-rgb, or None: it named no cell (the outline of a shape, a fault)."""
    plain, named = (re.search(rf'^\[TOS\] {line}=(\S+)', text, re.M) for line in ('ORDINARY_CELLS', 'CELL_RGB'))
    out = [(name, True) for name in plain[1].split(',')] if plain else [(cell.split(':')[0], cell.endswith(':0')) for cell in named[1].split(',')] if named else []
    return out if len(out) == len(BOARD) else None


def letters_of(notes, frame):
    """{cell: letter} that the tools themselves gave to the solver for a cell that is no plain rune to the reader: an enhanced rune, a rune under a shield, ice, GO, END, a sign, a lock, brackets. (A frozen
    rune has none: its letter is a placeholder.)"""
    out, by_name = {}, {name: letter for letter, name in turn.NAMES.items()}
    marked = notes.of('mark_info', frame)
    if marked:
        out.update({cell: by_name[name] for cell, name in {**marked[1]['exempt'], **marked[1]['plain']}.items()})
    info = notes.of('info_marks', frame)
    if info:
        out.update({cell: by_name[name] for cell, name in info[1][0].items()})
    for name in ('shield_marks', 'enhanced_marks', 'skull_marks'):   # (skull_marks: work order 166, an enhanced rune with a Pandora skull that the reader flags)
        said = notes.of(name, frame)
        if said:
            out.update({cell: letter[0] for cell, letter in said[1][0].items()})
    return out


def look(notes, frame, cells=()):
    """The Look of FRAME from what the tools read of it in this plan (NOTES), or None: the tools did not come to the reading of its cells, or the reader names no cell there (a shape, a darkened board).
    CELLS: the cells that the owner set in this plan: a letter that a tool gives for one of them can be his, so only the reader of the board speaks there.

    A letter: the colour of a plain rune, or the colour that the tools gave to the solver for a marked one. `?`: neither. The base of every other label (`Water^`, `Fire#`) is no reading of a colour: on the
    recorded boards `Water^` stands for a glowing rune of any colour.
    A word: see WORDS. `?`: the reader refuses the cell, or a reader sees something that it cannot name.
    Under the green grid (work order 164) every reader of the tools got the picture with the grid taken out, so that one counts here too. A Pandora skull lies above the grid: it is on the picture as it came."""
    under = notes.of('look', frame)
    over_grid, frame = (set(marks.analyse(frame).skulls), under[1].frame) if under else (set(), frame)
    text = notes.of('remember_badges', frame)
    labels = labels_of(text[0][0]) if text else None
    if labels is None or any(name == DARK for name, _ in labels):
        return None
    letters, by_name = {cell: letter for cell, letter in letters_of(notes, frame).items() if cell not in cells}, {name: letter for letter, name in turn.NAMES.items()}
    kinds, enhanced, skulls = notes.of('recognise', frame), notes.of('enhanced_marks', frame), notes.of('skull_marks', frame)
    seen, glowing = kinds[1] if kinds else state_kinds.recognise(frame), {cell for said in (enhanced, skulls) if said for cell in said[1][0]}
    found, badges = marks.analyse(frame), special_cells.badges_of(frame)   # both are there already: the memory of the service (memory.py), and the run of the reader that gave the labels
    if over_grid:
        found.skulls = set(found.skulls) | over_grid
    doubts = {**(getattr(badges, 'unsure', None) or {}), **badges.refused}
    sparks = marks.spark_scores(frame) if any('END mark' in why for _, why in doubts.values()) else None
    whole, tiles = re.match(r'owner_cell_mark:\S+ ([\w-]+): ', owner_cells.whole_board(frame, {BOARD[0]: ('w', True)}) or ''), state_kinds.to_board(frame)   # the name with which the tools refuse any set cell
    known = dict(found=found, seen=seen, enhanced=glowing, shocked=marks.find_shocked(frame), lightning=marks.halo_cells(frame))
    rows, out = [], {}
    for n, (cell, (label, sure)) in enumerate(zip(BOARD, labels)):
        x, y = cell
        plain = sure and label in special_cells.PLAIN
        spill = cell in glowing and '^' not in label   # the sparks of END beside the rune: the tools explained the label, so it is a plain rune
        why = doubts.get(cell, ('', ''))[1]
        if 'END mark' in why and int(sparks[y][x]) < marks.SPARK_MIN:
            why = ''   # the red glow of a Heart, as in special_cells.PreTouch._looks
        states = {one.state for one in seen.cells.get(cell, ())}
        word = 'fog' if label == 'Fog' or 'fogged' in states else 'purify' if label == 'PurifyMark' or 'purify_mark' in states else whole[1] if whole else None
        letter = letters.get(cell) or (by_name[label] if plain else UNNAMED)
        dim, tile = (cell,) if letter == 'l' and owner_cells.dimmed(frame, cell) else (), state_kinds.tile(tiles, x, y)   # the tools ask `dimmed` of a Light rune alone
        word = word or next(iter(owner_cells.named(cell, '' if plain or spill else label, rim=float(state_kinds.blessed_score(tile)), look=owner_cells.look_of(tile), badge=why, dim=dim, **known)), None)
        word = word or ('badge' if label.startswith('Badge?') else 'enhanced' if cell in glowing and not spill else None if plain or spill else UNNAMED)
        if word:
            out[cell] = word
        rows.append(UNNAMED if word == 'frozen' else letter)
    return Look([''.join(rows[a:a + COLUMNS]) for a in range(0, len(BOARD), COLUMNS)], out, bool(under or whole))


def letter_at(seen, cell):
    return seen.rows[cell[1]][cell[0]]


def together(before, now, cells, unknown=()):
    """The Look for an answer. BEFORE: the Look of an earlier answer about the same frame, or None. For the set CELLS the earlier word stands: what the PC reads by itself does not change because the owner
    said something about it. UNKNOWN: the cells of a refusal `unknown_rune`: the check of the cells refused them, also where the reader saw a plain rune."""
    now = now or before
    if now is None:
        return None
    words = dict(now.marks)
    for cell in unknown:
        words.setdefault(tuple(cell), UNNAMED)
    rows = [list(row) for row in now.rows]
    for x, y in cells if before else ():
        rows[y][x] = before.rows[y][x]
        words.pop((x, y), None)
        if (x, y) in before.marks:
            words[x, y] = before.marks[x, y]
    return Look([''.join(row) for row in rows], {cell: words[cell] for cell in BOARD if cell in words}, now.closed)


def said(text):
    """{cell: word} of the TEXT of a stop `owner_cell_mark:C,R NAME; C,R NAME and NAME: why` (or `C,R C,R NAME: why`): for the answer with this stop alone. It is no part of what the PC reads by itself: the
    colour of the owner can be the reason (a Light rune that is `dimmed`), and with another colour the same rune can be taken."""
    head, out = re.match(r'owner_cell_mark:(.*?): ', text), {}
    for cells, word in re.findall(r'(?:^|; )((?:[0-5],[0-4] )+)([\w-]+)', head[1]) if head else ():
        out.update({(int(cell[0]), int(cell[2])): word for cell in cells.split()})
    return out


def box_helps(text):
    """True when `Don't touch` lets the tools take every rune of the TEXT of a stop `owner_cell_mark`: each one has ONE mark, and that mark refuses only a rune that the route may touch (owner_cells.MARKS:
    `skull` and `brackets`). With each other mark that box loses the owner one more plan (review 161B, N1)."""
    head = re.match(r'owner_cell_mark:(.*?): ', text)
    marks = [re.sub(r'^(?:[0-5],[0-4] )+', '', one) for one in head[1].split('; ')] if head else []
    return bool(marks) and all(one in owner_cells.MARKS and owner_cells.MARKS[one][0] for one in marks)


def no_word_helps(seen, cells):
    """Issue #153, L5: True when no word of the owner opens a stop `unknown_rune` at CELLS: the tools take no set cell on this board, or they refuse one on this cell, with `Don't touch` too. SEEN: the Look.
    The text of the stop then ends with `Play this turn by hand.`, and the app has no `Tap Board to set it.` behind it (Runes.hint). A new picture can help all the same: a glow can pass."""
    words = [seen.marks.get(cell) for cell in cells] if seen else []
    return bool(seen) and (seen.closed or any(word in BOARD_WORDS or not owner_cells.MARKS.get(word, (True,))[0] for word in words))


def field(frame_id, seen, cells, known):
    """The field `reading` of an answer."""
    return dict(frame=frame_id, rows=list(seen.rows), marks={text_of(cell): seen.marks[cell] for cell in BOARD if cell in seen.marks}, cells=echo(cells),
                known=[dict(cell=text_of(cell), base=letter) for cell, letter in known.items()])


# ---- the records: what the owner said, for the confirm on the PC -----------------------------------------------------------------------
LOCK = 'labels.lock'      # review_queue.change makes it while it writes the sheet of the answers
PICTURES = 'app-frames'   # the folder of the review data with the picture of each planning frame that a record names. README.md: do not delete it


def to_learn(seen, cells):
    """{cell: letter} of the set CELLS that say something new: the PC had no colour there, a mark that it cannot name, or another colour (SEEN: what it read by itself). A cell that repeats the PC leaves no
    record. A rune with a mark that the tools NAME leaves none either (a skull and the brackets can be set with `touch: false`): a record says `normal`, which is not true for such a rune, and a confirmed
    one would be an example of a clean rune for the mark guard."""
    return {cell: letter for cell, (letter, _) in cells.items() if seen.marks.get(cell) not in owner_cells.MARKS and (letter_at(seen, cell) != letter or cell in seen.marks)}


def picture(review, frame):
    """The PNG of the planning FRAME (540x1170, the pixels of the recorder) in the review data. It is never the picture of the run folder: that one is deleted with the run."""
    path = Path(review) / PICTURES / f'{sha256(frame.tobytes()).hexdigest()[:24]}.png'
    if not path.is_file():
        path.parent.mkdir(parents=True, exist_ok=True)
        fresh = path.with_suffix('.new.png')
        if not cv2.imwrite(str(fresh), frame):
            raise OSError(f'{path.name} cannot be written')
        os.replace(fresh, path)
    return path


def locked(review):
    """True while a tool of the PC writes the sheet of the answers (review_queue.change)."""
    return (Path(review) / LOCK).exists()


def write(review, session, frame_id, frame, new):
    """One provisional record of the source `app` for each cell of NEW ({cell: letter}): state normal, handling normal, with the picture of FRAME. SESSION: the name of the run folder; FRAME_ID: the frame
    as this session names it. The item is made as the pane of the PC makes it (ask_user.ask). Returns [(cell, letter, why the store refused it or '')]; it raises only when no item can be made at all:
    FileExistsError when the PC saves its answers just now (`locked`). Then nothing is stored, and the same call can come again.
    A record that the store refuses leaves no row in the sheet of the answers (issue #159, L5): an empty row there is an open question for the owner. A row that was there before stays."""
    import ask_user   # not above: the review tools take a moment to load, and only a service that takes records needs them
    import judge_store
    import review_queue
    if locked(review):
        raise FileExistsError(LOCK)
    path, before = picture(review_queue.store(review), frame), set(review_queue.sheet(review_queue.store(review)))
    with contextlib.redirect_stdout(io.StringIO()):
        _, keys = ask_user.ask(path.parent, [text_of(cell) for cell in new], image=path.name, review=Path(review), reask=True)
    out = []
    for (cell, letter), key in zip(new.items(), keys, strict=True):
        try:   # no time of its own: a confirm names a record by its time stamp, and the store takes the clock of the PC
            judge_store.put(review, judge_store.make_app_record(key, dict(base=BASES[letter], states=['normal'], handling=review_queue.ORDINARY), session, frame_id, cell))
            out.append((cell, letter, ''))
        except (ValueError, OSError, KeyError) as error:
            out.append((cell, letter, f'{type(error).__name__}: {error}'))
    fresh = [key for (*_, why), key in zip(out, keys, strict=True) if why and key not in before]
    if fresh:
        def take_out(rows):
            for key in fresh:
                if key in rows and not any(value for name, value in rows[key].items() if name != 'id'):
                    del rows[key]
        for _ in range(20):
            try:
                review_queue.change(review, take_out)
                return out
            except FileExistsError:   # the PC saves: it holds the lock for some milliseconds
                time.sleep(0.05)
        out = [(cell, letter, f'{why} (its empty row stays: {LOCK})' if key in fresh else why) for (cell, letter, why), key in zip(out, keys, strict=True)]
    return out


# ---- the memory: a colour that the owner named before ----------------------------------------------------------------------------------
class Known:
    """The saved crops that the owner named: (a) the records of the app that are not `wrong` (a withdrawn one is `wrong` too), and (b) his own answers on the PC with the normal handling, each for one
    state alone (KnownStates.clean_exemplars: no conflict, no answer on hold). A changed sheet of (a) is read again at once. After a change of a sheet of (b) its crops are left out until a plan has read
    the answers again: an answer that the owner has corrected never comes back as a proposal.
    A crop whose own pixels read as ANOTHER colour than its answer (cell_colour.colour_of, the hue rule of the tools) is left out: a slip of the finger is not a memory. One of the 81 saved answers with the
    normal handling is so (it says Light and shows a Heart); without this rule it gave each wrong proposal of the recorded boards (REPORT, work order 161)."""

    def __init__(self):
        self.made, self.crops = None, []

    @staticmethod
    def _stat(path):
        with contextlib.suppress(OSError):
            found = path.stat()
            return found.st_mtime_ns, found.st_size

    def read(self, review, answers):
        """[(letter, crop, ...)] as `near` takes them. ANSWERS: the saved answers of the service (answers.Store)."""
        import cell_colour
        import judge_store
        import review_queue
        review = Path(review)
        rules, records = answers.at_hand(review), self._stat(review / judge_store.STORE)
        if self.made is None or self.made[0] is not rules or self.made[1:] != (review, records):
            letter_of, crops = {base: letter for letter, base in BASES.items()}, []
            for state in review_queue.STATES if rules else ():
                crops += rules.clean_exemplars(state)
            for key, record in judge_store.load(review).items():
                if judge_store.is_app(record) and record['status'] in ('provisional', 'confirmed') and record['base'] in letter_of:
                    crop = cv2.imread(str(review / 'items' / key / 'crop.png'))
                    if crop is not None and crop.shape == (180, 180, 3):
                        crops.append((record['base'], crop))
            self.crops = [(letter_of[base], *_bounds(cv2.resize(crop, (CELL, CELL), interpolation=cv2.INTER_AREA))) for base, crop in crops if cell_colour.colour_of(crop) in (None, base)]
            self.made = rules, review, records
        return self.crops

    def proposals(self, frame, seen, review, answers):
        """{cell: letter} for the cells of FRAME that have no colour of the PC (`?` in SEEN). None on a board on which the tools take no set cell (under the green grid the haze is on each cell too)."""
        asked = [cell for cell in BOARD if letter_at(seen, cell) == UNNAMED and not seen.closed]
        crops = self.read(review, answers) if asked else []
        out = {}
        for x, y in asked:
            colours = near(frame[TOP + CELL * y:TOP + CELL * (y + 1), CELL * x:CELL * (x + 1)], crops, y == ROWS - 1)
            if len(colours) == 1:
                out[x, y], = colours
        return out


def _bounds(small):
    """(SMALL, the lowest and the highest value that a pixel of an equal cell can have): see `near`."""
    box = np.ones((2 * turn.CELL_SHIFT + 1,) * 2, np.uint8)
    border = dict(borderType=cv2.BORDER_REPLICATE)
    return small, cv2.erode(small, box, **border).astype(np.int16) - turn.CELL_STRONG, cv2.dilate(small, box, **border).astype(np.int16) + turn.CELL_STRONG


def near(cell, crops, bottom=False):
    """The colours of the CROPS that look like CELL (90x90 BGR): turn.answer_pixels, the comparison of rule b. BOTTOM: a cell of the lowest row.
    A pixel outside the bounds of a crop differs by more than turn.CELL_STRONG at every shift, so a cell with too many of them fails that comparison whatever the shift. This is asked first, of every third
    row and column and then of all: it saves the 25 shifts for most crops, and it changes no answer."""
    out, last, wide = set(), turn.CELL_BOTTOM_BAND if bottom else CELL, cell.astype(np.int16)
    for letter, small, low, high in crops:
        if letter not in out and all(int(((wide[:last:n, ::n] < low[:last:n, ::n]) | (wide[:last:n, ::n] > high[:last:n, ::n])).any(axis=2).sum()) <= turn.CELL_MAX_STRONG for n in (3, 1)) \
                and turn.answer_pixels(cell, small, bottom):
            out.add(letter)
    return out


# ---- the table of the square -----------------------------------------------------------------------------------------------------------
def frames_of(folders):
    for folder in folders:
        for path in sorted(Path(folder).rglob('*.raw')):
            if path.stat().st_size == 540 * 1170 * 3:
                yield path, cv2.cvtColor(np.fromfile(path, np.uint8).reshape(1170, 540, 3), cv2.COLOR_RGB2BGR)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    p.add_argument('--square', nargs='*', metavar='FOLDER', required=True)
    a = p.parse_args(argv)
    if not a.square:
        import replay_session
        a.square = [replay_session.main_folder() / 'phone' / 'screenshots']
    count, hits, sets, nearest, point = 0, 0, Counter(), None, None
    for path, frame in frames_of(a.square):
        far = distances(frame)
        count, hits = count + 1, hits + square(frame)
        sets[tuple(map(tuple, (frame[at].tolist() for at in POINTS)))] += 1
        nearest, point = min(nearest or (999, ''), (max(far), path.name)), min(point or (999, ''), (min(far), path.name))
    print(f'{count} frames, {hits} with the square, {len(sets)} different sets of the four points; the check wants every point below {NEAR}')
    if count:
        print(f'nearest frame: its worst point is {nearest[0]} levels away ({nearest[1]}); nearest single point: {point[0]} levels away ({point[1]})')
    return 0


if __name__ == '__main__':
    sys.exit(main())
