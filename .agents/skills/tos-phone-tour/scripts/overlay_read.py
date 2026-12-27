"""Work order 104 (issue #57): the readers and the risk check behind `drag.py --overlay NAME` (frost 寒之氣, burn 灼熱地型, grid 結界地型). No device access.

Round 2 (review 104, the commander's strict decisions): the picture tests no longer EXPLAIN a reader flag on a cell of the route or the first batch. Such a flag refuses (as review 93
accepted); the scores below are only text in the refusal line, so that the operator sees why.

1. `read_cell`: a cell is READ when the hue vote (`marks.read_cell`) or the symbol (`symbol_runes.read_symbol`) names a colour with confidence; when both name one and the two differ the
   cell is a CONFLICT (no reading, named). A vote that is below its own limit is dropped (it is not a reading). Under frost the edge cells are washed pale: the hue vote reads 16 to 17
   cells of 30, the symbol reads most of the rest that are not hidden (gods-night/b: m375 cells 5,2 and 3,3 by the symbol 0.81 to 1.00, margin 0.64 to 0.77). Measured (builder and review
   104): no wrong colour against the typed board on the 6 recorded overlay boards (990 cells, 770 read) and on 10,375 cells with pasted overlays; on the 7,950 typed cells of the
   265 recorded plans the symbol reads 7,777 right, 150 not at all, 23 as another colour (21 of them one plan, m35, typed with all runes Water on a board that is not Water; 2 the cells
   that a portrait start replaces). A cell under flames (burn) or a steady frost haze reads nothing: it stays hidden.
2. `flag_evidence`: the solver reader (phone/autospin.js) puts a label on a cell with a state suffix (`Heart+` shield, `Dark&` curse, `Water^` shocked, `Wood%` no-entry, `Fire#`
   frozen, `Light$` fire hazard, `~` iced, `!` briar). Under an overlay it flags plain runes. Review 104 showed that none of the picture scores can clear such a flag: a real shield on an
   enhanced Heart scores 0.54 to 0.61 (plain cells up to 0.47, so the "gap" is not there) and under frost the rim score cannot see a shield at all (a pale off-rim share lowers it);
   the no-entry template is a Water rune with the sign and gives every other colour a plain score by construction (plain Water scores 0.76 to 0.86, the real signs 0.80 and 0.97 to 1.00);
   the shocked test rests on lossless captures and one frame. So every flag on a cell of the route or of the first batch refuses; `flag_evidence` only names the scores.
   Off the route and the first batch a flag is still taken for the overlay (order 93) EXCEPT a `+` or `%` whose test is not clearly plain (FLAG_TESTS: a shield score above 0.55, a sign
   score of 0.65 or more, or a cell that the sign detector names): such a state can still dissolve in a later batch.
3. `exposure`: what a cell that cannot be verified may cost. The cells outside the route and the first batch are not compared; a cell of them that the picture READS and that equals the
   typed colour is verified on this frame; the others (`unverified`: hidden by flames or haze) could hold another colour than the plan says. `first_dissolve` replays the route on the typed
   board (the first dissolve of all 300 recorded plans with a board, a route and a first batch is reproduced exactly) and `cascade` follows the dissolves without skyfall through EVERY batch
   (it reproduces the shield count and the first batch of all 33 recorded plans with a shield decision). For a plan with a shield decision every colour assignment of the unverified cells is
   run through the cascade (all 6^n when n is at most 5, else every assignment with at most 3 wrong cells: 16,176 boards for the 10 flame cells of m390, typed board included) and the send is refused when one of
   them breaks the rule (clear_none, clear_all, keep_one, keep:N) or when the plan cannot be judged (the replay does not reproduce the plan; more boards than the budget). For a plan with
   any other first-batch rule line (`*_RESULT=`, `*_TARGET=`, EDGE_NO_CLEAR_CELLS, CURSE_CELLS, PUZZLE_PLAN) any row or column window of three that contains an
   unverified cell and whose verified cells have one colour refuses. A rule that speaks about EVERY batch and is not the shield rule (EVERY_BATCH_LINES; also `--clear-all`: a hidden
   cell can be one more rune of the colour) cannot be judged by that window test, and the cascade does not follow it: with such a line (or a shield decision whose total does not equal the SHIELD_CELLS) ANY unverified cell refuses
   (round 3, review 104 Low 1). Round 3, Medium: the shield enumeration is paid ONCE (the gate frame); a live frame reuses the verdict only for the same question (`_covered`: the same
   plan, route, typed board, shield cells and rule, a subset of the cells, no larger wrong-cell bound), and the cascade of the enumeration is `cascade_fast` (about 5 times faster than
   `cascade`, the same batches). With no rule line the cost is the combo count (a wrong cell can add a line or join two planned groups: more or
   fewer combos) and, on burn columns and the frost ring, team HP (logged, a decision for the user).
"""
from collections import namedtuple
from pathlib import Path
import re
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
PHONE_TOOLS = HERE.parents[3] / 'phone' / 'tools'
for _p in (str(HERE), str(PHONE_TOOLS)):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import marks
import special_cells

Reading = namedtuple('Reading', 'letter how note')   # how: 'hue', 'symbol', 'hue+symbol', 'conflict' or None

SHIELD_PLAIN_MAX = 0.55
NOENTRY_PLAIN_MAX = 0.65
ARC_PLAIN_MAX = 0.05
ARC_PLAIN_CORNERS = 2


def read_cell(frame, x, y):
    """Reading of the cell (x, y) of a 540x1170 frame: the hue vote and the symbol, each only when confident; two that differ make a conflict (letter None, named)."""
    import symbol_runes
    hue, share = marks.read_cell(frame, x, y)
    name, sim, margin = symbol_runes.read_symbol(frame, x, y)
    h = marks.LETTERS[hue] if hue else None
    s = symbol_runes.NAME_LETTER[name] if name else None
    if h and s and h != s:
        return Reading(None, 'conflict', f'hue {h} ({share}), symbol {s} ({sim}, margin {margin})')
    if h and s:
        return Reading(h, 'hue+symbol', f'hue {share}, symbol {sim}')
    if h:
        return Reading(h, 'hue', f'hue {share}')
    if s:
        return Reading(s, 'symbol', f'symbol {sim}, margin {margin}')
    return Reading(None, None, f'hue {share}, symbol {sim} (margin {margin}): neither is confident')


def read_board(frame):
    return {(x, y): read_cell(frame, x, y) for y in range(5) for x in range(6)}


def check_typed_board(frame, letters, readings=None):
    """(agree, disagree, unreadable, conflicts): the cells that the pictures read and the typed letter equals, that they read and it differs from, that nothing reads, and the cells with two
    readings that differ (also unreadable for every use)."""
    readings = readings or read_board(frame)
    agree, disagree, unreadable, conflicts = [], [], [], []
    for cell, r in readings.items():
        if r.how == 'conflict':
            conflicts.append(cell)
        elif r.letter is None:
            unreadable.append(cell)
        elif letters.get(cell) == r.letter:
            agree.append(cell)
        else:
            disagree.append(cell)
    return agree, disagree, unreadable, conflicts


# ---------------------------------------------------------------------------------------------------------- the flags of the solver reader
def label_parts(label):
    """(name, suffix) of a reader label such as `Dark+&`, or (None, None) for a label of another shape (`Badge?Water/Dark`, `Shock?`)."""
    m = re.fullmatch(r'([A-Za-z]+)([^A-Za-z?/]*)', label or '')
    return (m[1], m[2]) if m else (None, None)


def _shield(frame, x, y, overlays):
    import state_kinds
    score = state_kinds.blessed_score(state_kinds.tile(state_kinds.to_board(frame), x, y))
    return score <= SHIELD_PLAIN_MAX, f'glass-shield rim score {score:.2f} (real shields 0.54 to 1.00, plain cells up to 0.47: no separation; blind under frost)'


def _noentry(frame, x, y, overlays):
    score = float(marks.noentry_scores(frame)[y, x])
    named = (x, y) in marks.find_noentry(frame)
    return score < NOENTRY_PLAIN_MAX and not named, (f'no-entry sign score {score:.2f} (the template knows a Water rune only)'
                                                     + (', the sign detector names it' if named else ''))


def _shocked(frame, x, y, overlays):
    share, corners = marks.halo_scores(frame)[(x, y)]
    named = (x, y) in marks.find_shocked(frame)
    return share <= ARC_PLAIN_MAX and corners <= ARC_PLAIN_CORNERS and not named, (f'lightning arc share {share:.2f} in {corners} corner(s) (shocked cells from 0.09)'
                                                                                    + (', the shock test names it' if named else '') + ('; under frost the blue haze reads like lightning' if 'frost' in overlays else ''))


FLAG_TESTS = {'+': _shield, '%': _noentry}   # used OFF the route only, to refuse an unclear state; never to pass a cell of the route or the first batch
EVIDENCE_TESTS = {'+': _shield, '%': _noentry, '^': _shocked}
NO_TEST = {'&': 'a curse badge cannot be told from the corner of a Dark or Heart rune under the overlay (no recorded real badge to calibrate on)',
           '$': 'the fire-hazard look is the reader\'s own flame test', '#': 'no picture test of a frozen rune under an overlay', '~': 'no picture test of an iced rune under an overlay',
           '!': 'no picture test of briar', '*': 'thorn', '@': 'GO tag'}


def flag_evidence(frame, cell, label, overlays):
    """Text for the refusal line of a reader flag on a cell of the route or the first batch: the picture numbers where a test exists, the reason where none does. It never clears the
    flag (round 2 of work order 104: no picture score is valid evidence of a missing state under an overlay)."""
    name, suffix = label_parts(label)
    if name is None:
        return f'label {label!r} is not a plain colour with state letters'
    if not suffix:
        return f'label {label!r} carries no state letter: the reader doubts the cell and no test says why'
    notes = []
    for ch in suffix:
        test = EVIDENCE_TESTS.get(ch)
        if test is None:
            notes.append(f'flag {ch}: {NO_TEST.get(ch, "no picture test")}')
        else:
            notes.append(f'flag {ch}: ' + test(frame, cell[0], cell[1], overlays)[1])
    return '; '.join(notes)


# ---------------------------------------------------------------------------------------------------------- what an unverified cell may cost
def _rows(text):
    return special_cells.plan_letters(text)


def first_dissolve(plan_text, path=None):
    """(board after the move, shielded cells after the move, first batch) of the plan's typed board: the held rune is swapped along PATH, then every row or column run of three or
    more is the first batch. None when the plan has no typed board or no route. (Not for a plan with 2消, the line TWO_MATCH: `_exposure` refuses an unverified cell of such a plan and does not use this answer.)"""
    letters = _rows(plan_text)
    if not letters:
        return None
    if path is None:
        m = re.search(r'^\[TOS\] PATH=(.*)$', plan_text, re.M)
        if not m:
            return None
        path = [tuple(map(int, p.split(','))) for p in m[1].split()]
    board = dict(letters)
    shield = {c: True for c in (special_cells.shield_cells(plan_text) or set())}
    for a, b in zip(path, path[1:]):
        board[a], board[b] = board[b], board[a]
        sa, sb = shield.pop(a, False), shield.pop(b, False)
        if sa:
            shield[b] = True
        if sb:
            shield[a] = True
    cleared = set()
    for y in range(5):
        for x in range(4):
            if board[x, y] == board[x + 1, y] == board[x + 2, y]:
                cleared |= {(x, y), (x + 1, y), (x + 2, y)}
    for x in range(6):
        for y in range(3):
            if board[x, y] == board[x, y + 1] == board[x, y + 2]:
                cleared |= {(x, y), (x, y + 1), (x, y + 2)}
    return board, set(shield), cleared


RULE_LINE = re.compile(r'^\[TOS\] (?!TOUCH_)([A-Z_]*_(?:RESULT|TARGET))=', re.M)
OTHER_RULE_LINES = ('EDGE_NO_CLEAR_CELLS', 'CURSE_CELLS', 'PUZZLE_PLAN')   # plan lines that name a first-batch demand without a RESULT or TARGET suffix (review 104, Low); TOUCH_GROUPS is left out: m390 is a touch plan


# Demands that the window test cannot judge, because it looks for lines of three in the FIRST batch only (review 104 round 2 and round 3, Low 1; issue #162). Every other *_RESULT and *_TARGET line
# of the solver speaks about the first batch or is judged in another way: the table with the reasons is in test_wo104_core.py, and its test finds a new line of the solver that is in neither.
EVERY_BATCH_LINES = ('EDGE_NO_CLEAR_CELLS', 'CURSE_CELLS', 'CURSE_RESULT', 'AVOID_CLEAR_RESULT', 'RESERVE_RESULT', 'TWO_MATCH', 'KEEP_RESULT', 'NO_SOLVABLE_RESULT', 'DISSOLVE_LATER_RESULT',
                     'TOTAL_COMBOS_TARGET', 'TOTAL_COMBOS_RESULT', 'WANT_GROUP_TARGET', 'WANT_GROUP_RESULT',
                     'TYPE_RUNES_RESULT', 'MOST_COMBOS_RESULT',   # work order 179: the runes of a type, and the combos, of the whole move
                     'CLEAR_ALL_TARGET',                    # every rune of the colour dissolves in the first batch: a hidden cell that IS such a rune breaks it with no line of three
                     'CONVERT_TARGET', 'CONVERT_RESULT')    # the drag changes the colour of runes: the replay of the route here does not


def every_batch_lines(plan_text):
    """The lines of EVERY_BATCH_LINES that the plan has."""
    return [name for name in EVERY_BATCH_LINES if re.search(rf'^\[TOS\] {name}=', plan_text or '', re.M)]


def rule_lines(plan_text):
    """The names of the plan's first-batch rule lines other than the shield decision (every `*_RESULT=` and `*_TARGET=` except TOUCH_*, and the lines of OTHER_RULE_LINES).
    The line of a wish (`--prefer`, work order 170) is no rule: a plan with it alone is a plain plan here."""
    names = {m[1] for m in RULE_LINE.finditer(plan_text or '')} - {'SHIELD_RESULT', 'PREFER_RESULT'}
    names |= {n for n in OTHER_RULE_LINES if re.search(rf'^\[TOS\] {n}=', plan_text or '', re.M)}
    return sorted(names)


def cascade(board, shield):
    """The dissolves of a board after the move WITHOUT skyfall (the runes above fall, nothing refills): (shielded runes cleared in each batch, runes left). BOARD is {cell: letter};
    SHIELD the cells of the shielded runes (a shield travels with its rune). Reproduces the shield count and the first batch of all 33 recorded plans with a shield decision."""
    cur = {c: (board[c], c in shield) for c in board}
    batches = []
    while True:
        cleared = set()
        for y in range(5):
            for x in range(4):
                a = [cur.get((x + i, y)) for i in range(3)]
                if all(a) and a[0][0] == a[1][0] == a[2][0]:
                    cleared |= {(x + i, y) for i in range(3)}
        for x in range(6):
            for y in range(3):
                a = [cur.get((x, y + i)) for i in range(3)]
                if all(a) and a[0][0] == a[1][0] == a[2][0]:
                    cleared |= {(x, y + i) for i in range(3)}
        if not cleared:
            return batches, cur
        batches.append(sum(1 for c in cleared if cur[c][1]))
        for c in cleared:
            del cur[c]
        for x in range(6):
            column = [cur.pop((x, y)) for y in range(4, -1, -1) if (x, y) in cur]
            for i, rune in enumerate(column):
                cur[(x, 4 - i)] = rune


_WINDOWS = tuple([tuple(y * 6 + x + i for i in range(3)) for y in range(5) for x in range(4)] + [tuple((y + i) * 6 + x for i in range(3)) for x in range(6) for y in range(3)])
_COLUMNS = tuple(tuple(y * 6 + x for y in range(4, -1, -1)) for x in range(6))   # bottom to top


def cascade_fast(letters, shield):
    """The same question as `cascade`, for the enumeration of many boards: LETTERS is a list of 30 colour letters (index y*6+x, row by row), SHIELD a list of 30 bools. Returns the list of
    shielded runes cleared in each batch (the same list as cascade()[0]; tested on every recorded shield plan and on random boards against `cascade`)."""
    cur, shielded = list(letters), list(shield)
    batches = []
    while True:
        cleared = set()
        for a, b, c in _WINDOWS:
            letter = cur[a]
            if letter is not None and letter == cur[b] == cur[c]:
                cleared.add(a)
                cleared.add(b)
                cleared.add(c)
        if not cleared:
            return batches
        batches.append(sum(1 for i in cleared if shielded[i]))
        columns = set()
        for i in cleared:
            cur[i] = None
            columns.add(i % 6)
        for x in columns:
            kept = [(cur[i], shielded[i]) for i in _COLUMNS[x] if cur[i] is not None]
            for n, i in enumerate(_COLUMNS[x]):
                cur[i], shielded[i] = kept[n] if n < len(kept) else (None, False)


def shield_rule_ok(rule, cleared, total):
    """Whether the shield decision RULE holds when CLEARED of TOTAL shielded runes dissolve in all batches; None for a rule that this check does not know."""
    if rule == 'clear_none':
        return cleared == 0
    if rule == 'clear_all':
        return cleared == total
    if rule == 'keep_one':
        return total - cleared >= 1
    m = re.fullmatch(r'keep:([1-9])', rule)
    if m:
        return total - cleared >= int(m[1])
    return None


COLOURS = ('w', 'f', 'g', 'l', 'd', 'h')
EXACT_MAX_CELLS = 5        # 6**5 = 7,776 boards: every colour assignment of the unverified cells
MAX_WRONG = 3              # above that: every assignment with at most this many cells that differ from the typed colour
MAX_BOARDS = 60000         # more boards than this: not judged, refused


def _assignments(cells, typed):
    """(list of {cell: colour} to try, 'exact' or 'at most 3 wrong cells') or (None, why) when the budget is exceeded."""
    import itertools
    n = len(cells)
    if n <= EXACT_MAX_CELLS:
        return [dict(zip(cells, combo)) for combo in itertools.product(COLOURS, repeat=n)], 'every colour of the unverified cells'
    from math import comb
    count = sum(comb(n, k) * 5 ** k for k in range(MAX_WRONG + 1))
    if count > MAX_BOARDS:
        return None, f'{count} boards for {n} unverified cells'
    out = []
    for k in range(MAX_WRONG + 1):
        for chosen in itertools.combinations(cells, k):
            for colours in itertools.product(*[[c for c in COLOURS if c != typed[cell]] for cell in chosen]):
                out.append({**{cell: typed[cell] for cell in cells}, **dict(zip(chosen, colours))})
    return out, f'every assignment with at most {MAX_WRONG} wrong cells of {n} ({len(out)} boards)'


Exposure = namedtuple('Exposure', 'judged windows shield_windows rules refused why')


_PASSED = []   # (question, unverified cells, wrong-cell bound) of the shield enumerations that passed in this process (the live veto must not pay for them again)


def wrong_bound(n):
    """How many wrong cells the enumeration covers for N unverified cells: all N (every colour of every cell) up to EXACT_MAX_CELLS, else MAX_WRONG."""
    return n if n <= EXACT_MAX_CELLS else MAX_WRONG


def _covered(question, unverified):
    """True when an enumeration that passed earlier in this process is provably the same question as the one for UNVERIFIED now: the same QUESTION (the plan text, the route, the typed
    board after the move, the shield cells, the shield rule) and a set of unverified cells that is a SUBSET of the earlier set (the assignments of a subset, the other cells typed, are
    among the assignments of the larger set, so a pass stays a pass), whose wrong-cell bound is not above what the earlier enumeration covered (an earlier bounded check of many
    cells does not cover every assignment of 4 or 5 cells: that is computed again). Anything else is not covered."""
    need = wrong_bound(len(unverified))
    return any(old_question == question and unverified <= old_cells and need <= old_bound for old_question, old_cells, old_bound in _PASSED)


def exposure(plan_text, path, unverified):
    """What the cells in UNVERIFIED may cost (see `_exposure`). The shield enumeration over all colour assignments takes seconds for the 10 flame cells of m390; the live veto runs inside the
    capture age limit (drag.MAX_CAPTURE_AGE, 3 s, never raised). So the enumeration is paid on the gate frame, and a live frame reuses the verdict only when `_covered` says that it is the same
    question; any other live frame enumerates again (and may be refused as too old)."""
    return _exposure(plan_text, path, set(unverified))


def _exposure(plan_text, path, unverified):
    """What the cells in UNVERIFIED (off the route and the first batch, not read equal to the plan on this frame) may cost. Returns an Exposure: judged (the replay of the route reproduces
    the plan's first batch), windows (row or column windows of three that can form), shield_windows (those with a shielded rune), rules (the plan's other first-batch rule lines), refused
    (True when the cost is a broken rule: the send must be refused) and why (a sentence for the log or the refusal)."""
    unverified = set(unverified)
    rules = rule_lines(plan_text)
    shield_found = special_cells.shield_result(plan_text)
    if not unverified:
        return Exposure(True, [], [], rules, False, 'no unverified cell outside the route and the first batch')
    replay = first_dissolve(plan_text, path)
    planned = special_cells.first_batch(plan_text)
    cells = ' '.join(f'{x},{y}' for x, y in sorted(unverified, key=lambda c: (c[1], c[0])))
    every = every_batch_lines(plan_text)
    if every:   # review 104 round 2, Low 1: a demand that neither the window test nor the cascade can follow (the cascade follows the shield rule only): stricter, no judgement
        return Exposure(False, [], [], rules, True, f'unverified cell(s) {cells} and the plan has line(s) {", ".join(every)} that speak about every batch, every rune of a colour or converted runes: the check looks for lines of three in the first batch only, so it cannot be judged')
    if shield_found is not None and (special_cells.shield_cells(plan_text) is None or len(special_cells.shield_cells(plan_text)) != shield_found[1]):
        return Exposure(False, [], [], rules, True, f'unverified cell(s) {cells}: the plan has a shield decision for {shield_found[1]} shielded runes but SHIELD_CELLS names '
                        f'{"none" if special_cells.shield_cells(plan_text) is None else len(special_cells.shield_cells(plan_text))}: the shield rule cannot be checked, so it cannot be judged')
    if replay is None or planned is None or replay[2] != planned:
        refuse = bool(rules) or shield_found is not None
        return Exposure(False, [], [], rules, refuse, 'the replay of the route on the typed board does not reproduce FIRST_WAVE_CLEARED, so the cost of ' + str(len(unverified))
                        + ' unverified cell(s) cannot be judged' + (' and the plan has a first-batch rule: refused' if refuse else ' (the plan has no first-batch rule line: combos only)'))
    board, shield, _ = replay
    windows = []
    for y in range(5):
        for x in range(4):
            windows.append([(x + i, y) for i in range(3)])
    for x in range(6):
        for y in range(3):
            windows.append([(x, y + i) for i in range(3)])
    possible = [w for w in windows if any(c in unverified for c in w) and len({board[c] for c in w if c not in unverified}) <= 1]
    shielded = [w for w in possible if any(c in shield for c in w)]
    name = lambda w: '-'.join(f'{x},{y}' for x, y in w)   # noqa: E731
    if shield_found is not None:
        # The shield decision speaks about EVERY batch: follow the cascade of every colour assignment of the unverified cells.
        rule = shield_found[3]
        typed_cleared = sum(cascade(board, shield)[0])   # the reference implementation, once
        if shield_rule_ok(rule, typed_cleared, len(shield)) is not True or typed_cleared != shield_found[0]:
            return Exposure(False, possible, shielded, rules, True, f'the cascade of the typed board ({typed_cleared} of {len(shield)} shielded runes dissolve) does not reproduce the plan ({shield_found[0]}, rule {rule}): '
                            f'the cost of unverified cell(s) {cells} cannot be judged')
        question = (plan_text, tuple(map(tuple, path)), tuple(sorted(board.items())), tuple(sorted(shield)), rule)
        if _covered(question, unverified):
            how = f'the verdict of the gate frame, which covered every assignment of these cells ({"every colour" if len(unverified) <= EXACT_MAX_CELLS else f"at most {MAX_WRONG} wrong cells"}; same plan, same typed board, same shield cells, a subset of its unverified cells)'
        else:
            tries, how = _assignments(sorted(unverified), {c: board[c] for c in unverified})
            if tries is None:
                return Exposure(False, possible, shielded, rules, True, f'{how}: the shield rule {rule} cannot be checked against unverified cell(s) {cells}')
            order = [(x, y) for y in range(5) for x in range(6)]
            letters = [board[c] for c in order]
            flags = [c in shield for c in order]
            index = {c: i for i, c in enumerate(order)}
            for assign in tries:
                changed = list(letters)
                for c, colour in assign.items():
                    changed[index[c]] = colour
                cleared = sum(cascade_fast(changed, flags))
                if shield_rule_ok(rule, cleared, len(shield)) is not True:
                    wrong = ', '.join(f'{x},{y}={assign[x, y]} (typed {board[x, y]})' for x, y in sorted(assign, key=lambda c: (c[1], c[0])) if assign[x, y] != board[x, y])
                    return Exposure(True, possible, shielded, rules, True, f'unverified cell(s) {cells}: with {wrong} {cleared} of {len(shield)} glass-shielded runes dissolve in some batch and the shield rule {rule} breaks')
            _PASSED.append((question, set(unverified), wrong_bound(len(unverified))))
            del _PASSED[:-8]
        shield_text = f'; the shield rule {rule} holds for {how} through every batch'
    else:
        shield_text = ''
    if possible and rules:
        return Exposure(True, possible, shielded, rules, True, f'unverified cell(s) {cells} could complete {len(possible)} line(s) of three (for example {name(possible[0])}) and the plan has first-batch rule line(s) '
                        + ', '.join(rules))
    if possible:
        return Exposure(True, possible, shielded, rules, False, f'unverified cell(s) {cells} could complete {len(possible)} line(s) of three or join planned groups: the combo count could differ from the plan '
                        '(the plan has no first-batch rule line' + (' and its shield rule holds' if shield_found is not None else '') + shield_text
                        + '; a hazard cell of the burn columns or the frost ring that joins such a line costs team HP, about 150k per wave on the burn waves of 2026-12-16)')
    return Exposure(True, possible, shielded, rules, False, f'unverified cell(s) {cells} cannot complete any line of three after the move' + shield_text)
