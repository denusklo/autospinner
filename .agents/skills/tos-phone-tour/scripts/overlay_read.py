"""Work order 104 (issue #57): the readers and the risk check behind `drag.py --overlay NAME` (frost 寒之氣, burn 灼熱地型, grid 結界地型). No device access.

Three things, each one only strengthens or closes a gap of the order 93 gate; nothing here opens a cell that the gate refused for a reason that this module cannot test:

1. `read_cell`: a cell is READ when the hue vote (`marks.read_cell`) or the symbol (`symbol_runes.read_symbol`) names a colour with confidence; when both name one and the two differ the
   cell is a CONFLICT (no reading, named). Under frost the edge cells are washed pale: the hue vote reads 16 to 17 cells of 30, the symbol reads the rest of the cells that are not hidden
   (gods-night/b: m375 cells 5,2 and 3,3 read by the symbol 0.81 to 1.00, margin 0.64 to 0.77, the hue vote reads neither). Measured on the 840 cell readings of the recorded overlay boards
   (m368, m373, m375, m376, m390, m391: reference and live captures): the symbol reading names a colour on 531 of them and never a wrong one against the typed board; on the 7,950 typed
   cells of the 265 recorded plans with a reference frame 7,777 read right, 150 read nothing, and 23 read a colour that is not the typed one (21 of them one plan, m35, typed with all
   runes Water on a board that is not Water; 2 of them the cells that a portrait start replaces). A cell under flames (burn) or under a heavy frost haze reads nothing: it stays hidden.
2. `explain_flag`: the solver reader (phone/autospin.js) puts a label on a cell with a state suffix (`Heart+` shield, `Dark&` curse, `Water^` shocked, `Wood%` no-entry, `Fire#` frozen,
   `Light$` fire hazard, `~` iced, `!` briar). Under an overlay it flags plain runes (order 93). A flag on a cell of the route or of the first batch is taken for the overlay ONLY when an
   independent picture test shows that the state is not there; a suffix without a test refuses. Tests (limits are the middle of the measured gap):
     `+` glass shield: the rim score of `state_kinds.blessed_score`: real shields 0.92 to 1.00 (washed or half covered 0.59 to 0.77); plain cells under the overlays at most 0.47 (m368 grid
         0.43 to 0.47). Limit 0.55: below it the cell is plain, at 0.70 and above it is a shield (the gate already handles that), between the two it is unclear and refuses.
     `%` no-entry sign: the template score `marks.noentry_scores`: real signs 0.80 and 0.81 (preset-run/s4), plain overlay cells at most 0.56. Limit 0.65, and the sign detector must not name the cell.
     `^` shocked: not on a frame with frost (the blue haze reads like lightning there: marks.py); else the lightning arc share `marks.halo_scores` at most 0.05 with at most two corners
         (real shocked cells 0.16 to 0.47 in three or four corners) and the cell is not in `marks.find_shocked`. A single frame can miss a pulse, so this test is for the strict side only: a cell that passes is plain
         on this frame, the same test runs on the gate frame and on every live frame.
   No test (no recorded real sample to calibrate it on): `&` curse badge (the badge signature is the colour of a Dark or Heart corner under the grid: 45 to 54 against the limit 55 of
   the reader; no real curse badge is recorded anywhere), `$` fire hazard (the reader's own flame look), `#` frozen, `~` iced, `!` briar, a label without a suffix, an unknown label.
3. `exposure`: what a cell that cannot be verified may cost. The cells outside the route and the first batch are not compared; a cell of them that the picture READS and that equals the typed
   colour is verified on this frame; the others (`unverified`: hidden by flames or haze) could hold another colour than the plan says, and one more line of three after the move would
   make the first batch bigger than planned. `first_dissolve` replays the route on the typed board (the first dissolve of all 282 recorded plans with a typed board and a
   FIRST_WAVE_CLEARED line is reproduced exactly) and `exposure` lists every row or column window of three that contains an unverified cell and whose verified cells all have one colour
   (or none): a window that CAN form. What that costs depends on the plan: with no rule line the cost is a longer first batch (more combos, no break); a plan with a glass-shield decision
   (SHIELD_RESULT) breaks it when a possible window holds a shielded rune; a plan with any other first-batch rule line (FIRST_WAVE_*, WANT_GROUP_*, ... _RESULT or _TARGET, except TOUCH_*)
   breaks when any window can form. Such a send is refused; if the replay of the route does not reproduce the plan's first batch, the plan is refused as not judgeable when it has rule lines.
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
    return score <= SHIELD_PLAIN_MAX, f'glass-shield rim score {score:.2f} (plain up to {SHIELD_PLAIN_MAX}, shield from {state_kinds.BLESSED_MIN})'


def _noentry(frame, x, y, overlays):
    score = float(marks.noentry_scores(frame)[y, x])
    named = (x, y) in marks.find_noentry(frame)
    return score < NOENTRY_PLAIN_MAX and not named, f'no-entry sign score {score:.2f} (plain below {NOENTRY_PLAIN_MAX}, real signs 0.80)' + (', the sign detector names it' if named else '')


def _shocked(frame, x, y, overlays):
    if 'frost' in overlays:
        return False, 'the lightning test is not valid under frost (blue haze in the cell corners)'
    share, corners = marks.halo_scores(frame)[(x, y)]
    named = (x, y) in marks.find_shocked(frame)
    return share <= ARC_PLAIN_MAX and corners <= ARC_PLAIN_CORNERS and not named, f'lightning arc share {share:.2f} in {corners} corner(s) (plain up to {ARC_PLAIN_MAX}, shocked cells 0.16 to 0.47)' + (', the shock test names it' if named else '')


FLAG_TESTS = {'+': _shield, '%': _noentry, '^': _shocked}
NO_TEST = {'&': 'a curse badge cannot be told from the corner of a Dark or Heart rune under the overlay (no recorded real badge to calibrate on)',
           '$': 'the fire-hazard look is the reader\'s own flame test', '#': 'no picture test of a frozen rune under an overlay', '~': 'no picture test of an iced rune under an overlay',
           '!': 'no picture test of briar', '*': 'thorn', '@': 'GO tag'}


def explain_flag(frame, cell, label, overlays):
    """(explained, why): True when every state letter of the reader label has an independent picture test that shows the state is NOT on this cell; why names the numbers or the letter
    that has no test. A label without a state letter (`Light`) or of another shape is never explained."""
    name, suffix = label_parts(label)
    if name is None:
        return False, f'label {label!r} is not a plain colour with state letters'
    if not suffix:
        return False, f'label {label!r} carries no state letter: the reader doubts the cell and no test says why'
    notes = []
    for ch in suffix:
        test = FLAG_TESTS.get(ch)
        if test is None:
            return False, f'flag {ch}: {NO_TEST.get(ch, "no picture test")}'
        ok, text = test(frame, cell[0], cell[1], overlays)
        notes.append(f'{ch} {text}')
        if not ok:
            return False, f'flag {ch} is not excluded: {text}'
    return True, '; '.join(notes)


# ---------------------------------------------------------------------------------------------------------- what an unverified cell may cost
def _rows(text):
    return special_cells.plan_letters(text)


def first_dissolve(plan_text, path=None):
    """(board after the move, shielded cells after the move, first batch) of the plan's typed board: the held rune is swapped along PATH, then every row or column run of three or
    more is the first batch. None when the plan has no typed board or no route."""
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


def rule_lines(plan_text):
    """The names of the plan's first-batch rule lines other than the shield decision and the touch lines (every `*_RESULT=` and `*_TARGET=`)."""
    return sorted({m[1] for m in RULE_LINE.finditer(plan_text or '')} - {'SHIELD_RESULT'})


Exposure = namedtuple('Exposure', 'judged windows shield_windows rules refused why')


def exposure(plan_text, path, unverified):
    """What the cells in UNVERIFIED (off the route and the first batch, not read equal to the plan on this frame) may cost. Returns an Exposure: judged (the replay of the route reproduces
    the plan's first batch), windows (row or column windows of three that can form), shield_windows (those with a shielded rune), rules (the plan's other first-batch rule lines), refused
    (True when the cost is a broken rule: the send must be refused) and why (a sentence for the log or the refusal)."""
    unverified = set(unverified)
    rules = rule_lines(plan_text)
    has_shield_rule = special_cells.shield_result(plan_text) is not None
    if not unverified:
        return Exposure(True, [], [], rules, False, 'no unverified cell outside the route and the first batch')
    replay = first_dissolve(plan_text, path)
    planned = special_cells.first_batch(plan_text)
    if replay is None or planned is None or replay[2] != planned:
        refuse = bool(rules) or has_shield_rule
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
    possible = []
    for w in windows:
        if not any(c in unverified for c in w):
            continue
        if len({board[c] for c in w if c not in unverified}) <= 1:
            possible.append(w)
    shielded = [w for w in possible if any(c in shield for c in w)]
    name = lambda w: '-'.join(f'{x},{y}' for x, y in w)   # noqa: E731
    cells = ' '.join(f'{x},{y}' for x, y in sorted(unverified, key=lambda c: (c[1], c[0])))
    if shielded and has_shield_rule:
        return Exposure(True, possible, shielded, rules, True, f'unverified cell(s) {cells} could complete a line through a glass-shielded rune (window {name(shielded[0])}): the shield rule of the plan could break')
    if possible and rules:
        return Exposure(True, possible, shielded, rules, True, f'unverified cell(s) {cells} could complete {len(possible)} line(s) of three (for example {name(possible[0])}) and the plan has first-batch rule line(s) '
                        + ', '.join(rules))
    if possible:
        return Exposure(True, possible, shielded, rules, False, f'unverified cell(s) {cells} could complete {len(possible)} line(s) of three: the first batch could be longer than planned '
                        '(more combos; the plan has no first-batch rule line' + (' and no possible line reaches a glass-shielded rune' if has_shield_rule else '')
                        + ': damage only, and a hazard cell of the burn columns or the frost ring that joins such a line costs team HP, about 150k per wave on the burn waves of 2026-12-16)')
    return Exposure(True, possible, shielded, rules, False, f'unverified cell(s) {cells} cannot complete any line of three after the move')
