"""Refuse a drag over a rune that autospin calls unknown or special unless the user answered for it.

Eval 2 (S3): the solver refused a board (ABORT=unknown-or-special 3,4:Water^), the agent judged the
rune from a crop, typed the board by hand and sent it through drag.py. A hand-written board file
cannot bypass this module: it reads the frames, not the plan. No device access of its own.

Rule: every cell that autospin's reader (--turn-frame --dry --inspect-cells --cell-rgb) reports as
unknown or special needs ONE user-verified answer for exactly those pixels (known_states evidence
rules: page answer, matching crop hash, no conflict). Otherwise the drag is refused before touch.
A puzzle-outline frame is not judged here (its own gates stay).

Known marks (marks.py): the GO tag and the red-spike END mark of a 始終盾 move every turn, so no per-pixel answer
can exist. A cell under such a mark needs no answer, but ONLY when the plan starts on the GO cell and ends on the
END cell and (if the plan carries its board) the plan's letters at those cells equal the colours seen under the
marks. The Pandora skull (user-verified harmless) is accepted the same way on a cell whose plan letter equals the
colour seen. Anything else unknown still needs a user answer.

Work order 50: a black-and-white rune (state monochrome) shows its symbol, so a user answer that names the type covers it like
any other. A question-mark rune (state hidden) has the type unknown; an answer without a colour never covers it: the drag is refused.

Work order 44: a rune under the grey no-entry sign (state no_solvable) is accepted when the plan log shows the colour as
blocked (NO_SOLVABLE= for every batch, or FIRST_WAVE_NO=) AND the first-batch cells it clears, read from
BOARD_AFTER_ROW and FIRST_WAVE_CLEARED, hold none of that colour. A rune under the lock glow (state locked) is accepted
when the plan log reports AVOID_CLEAR_RESULT (the predicted count of locked runes cleared, which the commander reads).

Work order 62 (animated states by KIND, state_kinds.py): the glow of a sticky rune, the glass shield (加護, state blessed) and
the beam over a shot row animate, so no two frames show the same pixels. The user's answer for ONE cell names the kind (the
crop becomes an exemplar of it). A cell is accepted when (1) state_kinds sees the kind with confidence, (2) a user answer
for that state exists (known_states.KnownStates.kind_handling: any cell, the handling was given) and (3) the plan obeys the
handling: sticky and shot cells (a touch stops the move, handling do not touch): the route does not start on, pass
through or end on such a cell, and may end on it only when the plan marks the cell as electric (`^` in its board rows:
the solver planned the stop) or says STOP_END_OK=x,y; blessed (a glass shield, plays as its base colour): the plan's letter at the cell is
the colour under the shield; thorn (the reader's `*`): the plan names the column in SEALED_COLS. One line per accepted cell
goes to PreTouch.notes (drag.py logs it).

Work order 74 (the glass shield is ONE state; user, 2026-12-12: "the 2 shield are the same", "definitely resolvable when match with 3"): the old state
`shield` and the state `blessed` are one state, a glass shield (加護); an old answer `shield` is read as `blessed` (known_states.py). A shielded rune
always dissolves when it is matched in three. What the PLAN does with it is the decision of the wave (the enemy skill): `clear_all` (every shielded
rune in the first batch), `keep_one` / `keep:N` (at least N stay after the drag) or `clear_none` (none in any group). Every recognised glass shield
(looked for on EVERY cell, flagged by the reader or not) is accepted only with (1) the user's answer for the state (handling normal) and (2) a plan
log that names the decision and proves it: SHIELD_CELLS lists the cell, SHIELD_RESULT=cleared k of n (first batch j); rule R ok with R one of the
four rules (the old floor `floor` is no decision), and the counts agree with BOARD_AFTER_ROW (the cells with `+`) and FIRST_WAVE_CLEARED. No plan
rule: refused with the three choices (turn.py and spin_one.py stop earlier, `plan_handoff:shield_decision`).

Work order 73 (frozen runes, user 2026-12-09 and 2026-12-12): a frozen rune can be moved, never dissolves and blocks a line it sits in.
state_kinds.py recognises the full ice crystal on EVERY cell (the reader may call it an ordinary colour or an unknown cell, so its flag
is not needed; a PARTLY iced rune is not frozen: the user labelled it `iced`, it can be dissolved, and it is handled as before). A frozen cell is accepted only when (1) a user answer for the state frozen exists and its handling is
"may be moved, does not dissolve" (any other handling, or no answer, refuses and asks once) and (2) the plan proves that it never
dissolves: its log lists the cell in FROZEN_CELLS, ends FROZEN_RESULT=frozen:n/n ok (no frozen rune is in any group of any batch of the
simulated drag) and no cell of FIRST_WAVE_CLEARED is a Frozen cell of BOARD_AFTER_ROW. A plan without these lines (made by hand, or by a
solver that did not know the cell) is refused. The route itself is not restricted: it may start on, pass through and end on a frozen cell. An unknown look (a hazy cell far from every sticky example, a shield below the
limit, a flag that no kind explains) still refuses and asks. A mark whose colour cannot be read (a skull under a thorn)
refuses only when its cell is on the route or in the first-batch clear (FIRST_WAVE_CLEARED); otherwise it is accepted with a
log line.

Work order 77 (user, 2026-12-12, shown the emulator pictures fz01.png and p01.png):
  iced (凍結, state iced): "six Light runes with white ice crystals over the lower two-thirds, the yellow top still visible; the skill text says Light
  runes first become 凍結 and at the end of the turn get 冰封. My reading: this look is 凍結 = your 'iced' (can still dissolve); 冰封 is 'frozen'." User:
  "correct". state_kinds.py recognises the look on EVERY cell (kind iced); the rune plays as its base colour (read from the visible top: marks.base_colour
  iced=True) and dissolves normally. It is accepted when the user answered the state iced (handling must clear, clear only if useful or normal: all three say
  that the rune can be dissolved; the older answers fire:iced and heart:iced of 2026-12-06 are such answers) and the plan's colour at the cell agrees. An
  iced rune that is not dissolved this turn becomes frozen (冰封) at the end of it: the note says that clearing it is usually wanted; it is NOT forced.
  position (yellow corner brackets, state position): "the brackets mark those specified positions and are only information; the runes inside play normally"
  (user: "correct"). marks.py reads the brackets and the base colour of the rune inside; the cell is accepted when the user answered the state position (handling
  normal) and the plan's colour agrees. The wave rule that uses the positions (符石轉光: the kinds at the marked positions turn to Light at the end of the turn)
  is a plan note, never a solver constraint.

Work order 85 (user rule of 2026-12-09: an enhanced rune plays as its base colour; the commander named the eye badge "a known state, base colour" on 2026-12-13):
the kind race_badge (enhanced race rune, the eye badge at the top right of the cell). ONE reader decides (phone/badge-runes.js, run by autospin.js), ONE
data file holds the rule and its source (phone/tools/known-kinds.json, phone/tools/badge_kind.py); the gate takes the reading from the BADGE_* lines of the
same node run that inspect() makes, so a gate and the solver cannot disagree. A cell of this kind is accepted as its base colour with handling normal WITHOUT a
per-pixel user answer (the rule is on record; the policy can ask for an answer again: user_answer_needed). PreTouch._badges still refuses: any other mark on
the same cell (a state kind of state_kinds.py, a mark of marks.py, a reader flag), a badge whose colour is not read with confidence (named with its two candidate
colours), a plan whose colour at the cell differs, and a change of the set of badge cells between two captures of the same gate (preflight and veto).

Work order 116: a board with a cell hidden by FOG (迷霧 / 霧化, kind fogged), with a 淨化印記 mark (kind purify_mark) or with a darkened board (a story dialog, a fade, a
page that is no board) is refused by name in PreTouch, on every capture and before any other rule. No saved user answer, plan line, route or named overlay opens it. The
owner decided on 2026-12-22 that the tools stop on ANY fog; the rule of the mark is not proven by a live wave. Two readers look: state_kinds.blocked_cells (this frame)
and the labels of the node reader (Fog, Fog?, PurifyMark, Dim); one of them is enough to refuse. A grey cell that is neither clearly fog nor in a hurricane column is kind unclear_fog
(`Fog?`): refused too, never a plain colour.
ONE override (round 2), for the 淨化印記 mark only: drag.py --allow-kind purify_mark --allow-cells C,R+C,R (never spin.sh or turn.py). It is the tracked exception rule for marks (docs/game/
backlog.md): the commander has checked the screenshot against the enemy skill text. The cells must be EXACTLY the cells that both readers mark, on every capture. Skipped: the per-pixel answer of
these cells. Not skipped: everything else, also on these cells (PreTouch._exception_cells: the plan letter, the reader's label under the mark and the hue of the rune must be one colour).

Work order 127 (owner decisions of 2026-12-22, issues #16, #6, #3, #79):
  no-entry sign (state no_solvable): the rule of work order 44 accepted FIRST_WAVE_NO= alone. Now the plan must carry NO_SOLVABLE= for the colour and NO_SOLVABLE_RESULT=colour:0 ok: the colour never
  dissolves in ANY batch of the plan, so the plan does not count on a cascade of it. A plan with FIRST_WAVE_NO= only is refused (a later batch could hold a group of the blocked colour). And the colour
  under the sign needs the user's answer for THAT colour with the handling "may be moved, does not dissolve" (the stored answer of 2026-12-13 names Water; another colour under a sign is refused and asked).
  locked runes: a plan never clears one. AVOID_CLEAR_RESULT must say locked_cleared=0 (LOCKED_CLEAR_LIMIT); else refused, the board is a hand-off.
  sticky: (a) the handling of the state sticky is always "do not touch": a stored answer that names sticky with the handling normal (the three answers of 2026-12-09) never opens a cell as a normal rune;
  a cell whose pixels have such an answer is a stop cell. (b) STICKY_DECLARED (spin_one.py and turn.py with --sticky: the operator read the enemy text; the cells come from the picture, marks.sticky_look)
  names cells that are judged by PreTouch._sticky: each has the glow haze on this capture, no other cell has it, none looks shocked, the ring colour of each is the plan's colour, the user answered
  sticky, and the route never enters one (no start, no pass, no end).
  淨化印記 under --allow-kind purify_mark: the rune under the mark must be a CLEAN rune (marks.sign_over): a no-entry sign over it refuses by rule (gods-night/b c44-after.png).

Work order 175 (issues #168, #169; the reader is rune_light.py): a plain rune with a light over it is never an enhanced one (_enhanced_notes). Locked runes: a plan on a board with locked runes carries
AVOID_CLEAR_RESULT also when the node reader flags none of them (it calls a locked Fire rune plain), and its colour at each is the one of the saved rune that lies below the glow (_rune_states).
Issue #194: a board with locked runes on which the node reader is sure of the outline of a shape (ABORT=puzzle_outline) is refused (known_marks). Sticky
runes: no route enters a cell with the splash, in no phase of it and in no plan (_kinds: it refuses, it explains nothing); with STICKY_DECLARED each such cell must be a declared one (_sticky).

Work order 160 (issue #144): the runes that the OWNER set in the app (OWNER_CELLS; the rules are in owner_cells.py). PreTouch._owner judges them on every capture and the rules above do not judge
them again: no mark that the word of the owner does not cover, the plan plays the colour of the owner, the route keeps out of a cell that it must not touch, and the capture before the touch shows
the pixels of the planning capture there and nothing new. Every other cell keeps every rule.

Work order 164 (issue #145): a board under the green grid 結界地型 that spin_one.py planned (`overlay` is grid_board.PLANNED). PreTouch takes the grid out of the reference and of every live picture
(_without_grid) and then judges THAT picture with every rule above, as on a board without the grid: nothing is explained by the grid, so a real mark under it still refuses. A Pandora skull lies ABOVE the
grid: it is looked for on the picture as it came. A typed plan with `drag.py --overlay grid` keeps the rules of the work orders 93 and 104.
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / 'phone' / 'tools'))
import layout  # board geometry, HUD regions and anchors of the game version in layouts/CURRENT
import subprocess as sp
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
PHONE = ROOT/'phone'
PLAIN = ('Water', 'Fire', 'Wood', 'Light', 'Dark', 'Heart')
ORDINARY_HANDLING = 'normal (no special rule)'
MOVABLE_HANDLING = 'may be moved, does not dissolve'   # review_queue.MOVABLE: the handling of the state frozen (work order 73)
ICED_HANDLINGS = ('must clear', 'clear only if useful', ORDINARY_HANDLING)   # work order 77: every handling that says "an iced rune can be dissolved" (the old answers fire:iced, heart:iced say must clear)
ICED_NOTE = ('iced (凍結): it plays as its base colour and dissolves normally; when it is not dissolved this turn it becomes frozen (冰封) at the end of the turn '
             'and then cannot be dissolved for 3 turns, so clearing iced runes this turn is usually wanted (a note, not forced)')
BADGE_FLAG = r'Badge\?[A-Za-z]+(?:/[A-Za-z]+)*'   # the reader's label of an eye badge whose colour vote is not sure (phone/badge-runes.js)
BADGE_BOARD_MIN = 20   # work order 89: a board with this many accepted eye-badge cells is a badge board (the ones seen had 28 of 30)
END_SPILL_RED = 0.03   # work order 96: the share of a neighbour of END that may be red outside the END sparks (the fire hazard has 0.06 and more)
LOCKED_CLEAR_LIMIT = 0   # work order 127 (owner decision 2026-12-22, issue #16): the most locked runes a plan may clear in all batches: none, until a live wave shows the real cost
SHOCKED_MAX = 12   # work order 89: 8 shocked cells were seen (諸神 W2); the limit has headroom
POSITION_SHIELD_MAX = 0.35   # work order 107: the glass-shield rim score (state_kinds.blessed_score) up to which a `+` inside position brackets is the glow of the bracket (19 W1 captures: 0.07 to 0.20; real shields 0.54 to 1.00)
POSITION_NOTE = ('yellow position brackets: information only, the rune inside plays as its colour; the wave rule that uses the positions '
                 '(the skill of the wave that names them, for example 符石轉光: at the end of the turn every rune of the same kind as the runes at the marked positions becomes Light) '
                 'is a plan note, not a solver constraint')
BLOCK_LABELS = {'Fog': 'fogged', 'Fog?': 'unclear_fog', 'PurifyMark': 'purify_mark', 'Dim': 'dark'}   # work order 116: the labels of phone/autospin.js (STOP_KINDS) that no rule may explain
BLOCK_REASONS = {
    'fogged': 'fog (迷霧 / 霧化) hides the rune, so its colour is not known; the tools stop on any fog (owner decision 2026-12-22)',
    'unclear_fog': 'a grey cell that is neither clearly fog nor in a hurricane column, so no rune is read; capture again',
    'purify_mark': 'a rune with the 淨化印記 mark; no plan until a live wave shows the rule of the mark',
    'dark': 'the board is darkened (a story dialog, a fade or a page that is no board), so no rune is read; capture again when the board is clear'}
ASK_KIND = ('Run phone/tools/ask_user.py RUN {cells} --image FRAME.png on this frame and let the user answer with the state {state} '
            'and its handling (one answer for any cell names the kind), then plan again.')
ASK = ('Run phone/tools/ask_user.py RUN {cells} --image FRAME.png on this frame, let the user answer on the '
       'review page, then plan again. A hand-written board file does not replace the answer.')


def _small(frame):
    """The 540x1170 frame of a full frame (a native 1080x2340 PNG is scaled down)."""
    import cv2
    return cv2.resize(frame, (540, 1170), interpolation=cv2.INTER_AREA) if frame.shape[:2] == (2340, 1080) else frame


class Refused(ValueError):
    """Caller converts this into drag.GuardRefusal (exit 1, no touch)."""


def _board_tokens(text):
    """{row: [6 tokens]} of the plan's board: the BOARD_ROW lines, else the first table after `BOARD — DETECTED`."""
    rows = {}
    for m in re.finditer(r'^\[TOS\] BOARD_ROW([0-4])=(.*)$', text or '', re.M):
        tokens = [c.strip().split(':')[0] for c in m[2].split(',')]
        if len(tokens) == 6:
            rows[int(m[1])] = tokens
    if len(rows) != 5:
        rows = {}
        after = (text or '').split('BOARD — DETECTED', 1)
        if len(after) == 2:
            for m in re.finditer(r'^\[TOS\] r([0-4]) +\| (.*)$', after[1], re.M):
                tokens = [c.strip() for c in m[2].strip().strip('|').split('|')]
                if len(tokens) == 6 and int(m[1]) not in rows:
                    rows[int(m[1])] = tokens
    return rows


def plan_letters(text):
    """{(x, y): letter} from the BOARD_ROW lines of a plan log, or {} when the plan carries no board (or a cell has a
    flag such as `*` that this reader does not name: no colour check is made then; work order 62 left this as it was)."""
    names = {'Water': 'w', 'Fire': 'f', 'Wood': 'g', 'Light': 'l', 'Dark': 'd', 'Heart': 'h'}
    rows = {}
    for m in re.finditer(r'^\[TOS\] BOARD_ROW([0-4])=(.*)$', text or '', re.M):
        cells = [names.get(c.strip().rstrip('!^%+').split(':')[0]) for c in m[2].split(',')]
        if len(cells) == 6 and all(cells):
            rows[int(m[1])] = cells
    if len(rows) != 5:
        return {}
    return {(x, y): rows[y][x] for y in range(5) for x in range(6)}


def plan_suffixes(text):
    """{(x, y): suffix characters of the cell token} from the plan's board rows (`Water^`, `Heart*` ...)."""
    rows = _board_tokens(text)
    if len(rows) != 5:
        return {}
    return {(x, y): re.sub(r'^[A-Za-z]+', '', rows[y][x]) for y in range(5) for x in range(6)}


def sealed_columns(text):
    """The columns of `[TOS] SEALED_COLS=[0,5]` (thorn), or None when the plan has no such line."""
    m = re.search(r'^\[TOS\] SEALED_COLS=\[([0-9, ]*)\]', text or '', re.M)
    return None if m is None else {int(c) for c in re.findall(r'\d', m[1])}


def first_batch(text):
    """The cells that the first dissolve of the plan clears (FIRST_WAVE_CLEARED), or None when the plan does not say."""
    m = re.search(r'^\[TOS\] FIRST_WAVE_CLEARED=(.*)$', text or '', re.M)
    return None if m is None else {tuple(map(int, p.split(','))) for p in m[1].split()}


def stop_end_ok(text):
    """Cells that the plan says its route may end on although a touch stops the move there (`STOP_END_OK=x,y ...`)."""
    cells = set()
    for m in re.finditer(r'^\[TOS\] STOP_END_OK=(.*)$', text or '', re.M):
        cells |= {tuple(map(int, p.split(','))) for p in m[1].split() if re.fullmatch(r'\d,\d', p)}
    return cells


# Work order 74: the decision of a wave for the glass-shield (加護) runes. The plan or the command line names one of these (--shield-rule=...);
# the solver log says which one it applied (SHIELD_RESULT=...; rule R ok).
SHIELD_RULES = ('clear_all', 'keep_one', 'keep:N', 'clear_none')
SHIELD_DECISION = ('Glass-shield runes (加護) are on the board and the wave has NO decision for them. Read the enemy skill text of this wave '
                   '(what it says about the shielded runes), then give the wave ONE of: clear_all (every shielded rune dissolves in the first batch), '
                   'keep_one or keep:N (shielded runes may dissolve, at least N stay after the drag), clear_none (no shielded rune is in any group). '
                   'In a stage plan: wave solver field "shield-rule"; typed: --shield-rule=VALUE. A shielded rune always dissolves when it is matched in three; '
                   'the rule is the decision of the wave, never a default.')


def shield_cells(text):
    """The cells of `[TOS] SHIELD_CELLS=x,y ...` (the glass-shield runes the solver knew before the drag), or None when the plan has no such line."""
    m = re.search(r'^\[TOS\] SHIELD_CELLS=(\S.*?)(?: \(|$)', text or '', re.M)
    return None if m is None else {tuple(map(int, p.split(','))) for p in m[1].split() if re.fullmatch(r'\d,\d', p)}


def shield_result(text):
    """(cleared, total, first, rule, ok) of `[TOS] SHIELD_RESULT=cleared k of n (first batch j); rule R ok`, or None."""
    m = re.search(r'^\[TOS\] SHIELD_RESULT=cleared (\d+) of (\d+) \(first batch (\d+)\); rule (\S+) (ok|MISS)', text or '', re.M)
    return None if m is None else (int(m[1]), int(m[2]), int(m[3]), m[4], m[5] == 'ok')


def cv2_error():
    import cv2
    return cv2.error


def upscale(frame):
    """The same 1080x2340 pixels that review crops are cut from (rune_data.frame)."""
    import native_frame   # phone/tools (on the path since the import of layout); work order 134: the same pixels on every machine
    if frame.shape == (1170, 540, 3):
        return native_frame.to_native(frame)
    if frame.shape == (2340, 1080, 3):
        return frame
    raise Refused('Cannot inspect a frame of shape %s.' % (frame.shape,))


def crop_png(full, x, y):
    import cv2
    b = layout.load().board()
    top, left, cell = b['top'] + b['cell']*y, b['left'] + b['cell']*x, b['cell']
    tile = full[top:top+cell, left:left+cell]
    ok, png = cv2.imencode('.png', tile)
    if not ok:
        raise Refused('Cannot encode the cell crop.')
    return png.tobytes()


def inspect(frame, timeout=10, detail=False):
    """Return None for 30 plain runes or a puzzle frame, else the list of (x, y, label) special cells.
    With detail=True a puzzle-outline frame returns the string 'puzzle' (work order 56: the STATUS line must not call it ordinary)."""
    import cv2
    upscale(frame)  # shape check
    image = cv2.resize(frame, (1080, 2340), interpolation=cv2.INTER_NEAREST) if frame.shape == (1170, 540, 3) else frame
    rgba = cv2.cvtColor(image, cv2.COLOR_BGR2RGBA).tobytes()
    try:
        proc = sp.run(['node', str(PHONE/'autospin.js'), '--turn-frame', '--dry', '--inspect-cells', '--cell-rgb', *(['--outline-ignored'] if OUTLINE_IGNORED is not None else [])],
                      input=rgba, stdout=sp.PIPE, stderr=sp.STDOUT, timeout=timeout, check=False)
    except (OSError, sp.TimeoutExpired) as error:
        raise Refused(f'Cannot inspect the cells before touch ({type(error).__name__}). No touch.') from error
    text = proc.stdout.decode('utf-8', 'replace')
    remember_badges(frame, text)
    if proc.returncode:
        raise Refused('The cell reader failed before touch. No touch. ' + text.strip()[:160])
    if detail and re.search(r'^\[TOS\] ABORT=puzzle_outline', text, re.M):
        return 'puzzle'
    if re.search(r'^\[TOS\] ORDINARY_CELLS=', text, re.M) or re.search(r'^\[TOS\] ABORT=puzzle_outline', text, re.M):
        return None
    if not re.search(r'^\[TOS\] ABORT=unknown-or-special ', text, re.M):
        raise Refused('The cell reader gave no usable answer. No touch. ' + text.strip()[:160])
    entries = re.search(r'^\[TOS\] CELL_RGB=(\S+)', text, re.M)
    cells = entries[1].split(',') if entries else []
    if len(cells) != 30:
        raise Refused('The cell reader gave an incomplete cell list. No touch.')
    special = []
    for i, entry in enumerate(cells):
        name, _, rest = entry.partition(':')
        unknown = rest.rsplit(':', 1)[-1] != '0'
        if unknown or name not in PLAIN:
            special.append((i % 6, i // 6, name))
    if not special:
        raise Refused('The cell reader refused the board but named no cell. No touch.')
    return special


STICKY_DECLARED = None   # work order 127: {(x, y): colour name} of the sticky cells of the move that spin_one.py plays with --sticky (set for one move, like OUTLINE_IGNORED); None = no declared sticky cell
OUTLINE_IGNORED = None   # work order 90: a Decision of outline_play.py while a tool plays the outline board of a shape shield that the team ignores (see outline_scope)
OWNER_CELLS = None   # work order 160: {(x, y): (letter, may the route touch it)} of the runes that the owner set in the app, for the time of one spin_one.run (owner_cells.py; the service sets it again for the check of the live frame); None = no set cell


class outline_scope:
    """`with special_cells.outline_scope(decision):` the node reader of inspect() is asked to READ the cells of a frame that carries a puzzle outline (--outline-ignored) instead of
    stopping on it, for every reading inside the block (the cell inspection, the badge reading, the gate before the touch). The decision comes from outline_play.decide; every cell
    must still pass its own check (the reader aborts on an unknown or special cell as on any board). None = no change."""

    def __init__(self, decision):
        self.decision = decision

    def __enter__(self):
        global OUTLINE_IGNORED
        self.before, OUTLINE_IGNORED = OUTLINE_IGNORED, self.decision if self.decision is not None else OUTLINE_IGNORED
        return self

    def __exit__(self, *exc):
        global OUTLINE_IGNORED
        OUTLINE_IGNORED = self.before
        return False


_REAL_INSPECT = inspect   # the reader of this module (the default inspector of PreTouch); a test may patch the name `inspect`, never this one
_ABORTS = {}   # frame digest -> 'puzzle_outline' / 'puzzle_outline_uncertain' when the node reader stopped on it (work order 89), else None
_UNDER = {}   # frame digest -> {cell: label} that the node reader gives without the 淨化印記 mark (its line PURIFY_UNDER; work order 116 round 2)
_BADGES = {}   # frame digest -> badge_kind.Badges of the node run that inspect() made for it (work order 85); a few entries
_LABELS = {}   # frame digest -> {cell: label} of the runes that the node reader calls plain and known in that run (work order 160)


def _frame_key(frame):
    import hashlib
    return hashlib.sha1(frame.tobytes()).hexdigest() + str(frame.shape) + ('|outline-ignored' if OUTLINE_IGNORED is not None else '')   # work order 90: the same frame read with and without the flag is two readings


def remember_badges(frame, text):
    """Keep the BADGE_* reading of the node run of inspect() for FRAME, so a gate reads the kind from the SAME run as the cell list."""
    sys.path.insert(0, str(PHONE/'tools'))
    import badge_kind
    if len(_BADGES) >= 8:
        _BADGES.pop(next(iter(_BADGES)))
    _BADGES[_frame_key(frame)] = badge_kind.parse(text)
    stop = re.search(r'^\[TOS\] ABORT=(puzzle_outline\w*)', text, re.M)   # work order 89: why a capture gave no cells at all
    if len(_ABORTS) >= 8:
        _ABORTS.pop(next(iter(_ABORTS)))
    _ABORTS[_frame_key(frame)] = stop[1] if stop else None
    under = re.search(r'^\[TOS\] PURIFY_UNDER=(.*)$', text, re.M)
    if len(_UNDER) >= 8:
        _UNDER.pop(next(iter(_UNDER)))
    _UNDER[_frame_key(frame)] = {(int(p[0]), int(p[2])): p[4:] for p in under[1].split()} if under else {}
    entries = re.search(r'^\[TOS\] (?:ORDINARY_CELLS|CELL_RGB)=(\S+)', text, re.M)   # `Water,Fire,...` for 30 plain runes, else `Water:r.g.b:unknown,...`
    if len(_LABELS) >= 8:
        _LABELS.pop(next(iter(_LABELS)))
    _LABELS[_frame_key(frame)] = {(i % 6, i // 6): entry.split(':')[0] for i, entry in enumerate(entries[1].split(',') if entries else ()) if entry.split(':')[0] in PLAIN and not entry.endswith(':1')}


def plain_labels(frame):
    """Work order 160: {cell: label} of the runes of FRAME that the node reader calls plain and known, from the node run that inspect() made for it; {} when it was not read."""
    return _LABELS.get(_frame_key(frame), {})


def under_marks(frame):
    """{cell: the reader's label without the 淨化印記 mark} of FRAME, from the node run that inspect() made for it; {} when it was not read or has no mark."""
    return _UNDER.get(_frame_key(frame), {})


def badges_of(frame):
    """badge_kind.Badges of FRAME (cells with the eye badge, accepted with a colour or refused). Runs inspect() when this frame was not read yet.
    A frame that the reader cannot read gives no badges (the caller's other checks refuse it)."""
    sys.path.insert(0, str(PHONE/'tools'))
    import badge_kind
    key = _frame_key(frame)
    if key not in _BADGES:
        try:
            inspect(frame)
        except Refused:
            return badge_kind.NONE
    return _BADGES.get(key, badge_kind.NONE)


def judge_store_context(run=None, turn=None):
    """Where a provisional judge answer was used (work order 76): the run folder and the turn (the reference frame) of this check."""
    sys.path.insert(0, str(PHONE/'tools'))
    import judge_store
    return judge_store.context(run, turn)


def _no_badges():
    sys.path.insert(0, str(PHONE/'tools'))
    import badge_kind
    return badge_kind.NONE


def end_spill_explained(frame, end, cells, position_cells=()):
    """Work order 96 (item 2): {cell: (colour name, vote share)} of the cells next to the END mark that the reader flags with a lone `$` (`Light$`) only because the red END sparks spill over
    the border (2026-12-17: m5 w2o, w4i). The reader's fire-hazard test counts spark pixels on a Light rune. A cell is explained when ALL hold: an END spark (a sliver that points at the END
    cell) has its centre in it; the reader's flag is the lone `$` of the colour that it names; the cell shows no shock (white test or lightning) and no position bracket; it has no bright red
    outside the sparks (at most END_SPILL_RED of its pixels: a fire hazard has 0.06 and more, a Fire rune 0.4); and read with the sparks painted out (marks.end_neighbour_colour: 85 percent of
    the hue vote) its colour is confident and the one that the label names. The caller compares the colour with the plan's letter."""
    import marks
    labels = {(x, y): label for x, y, label in cells}
    candidates = sorted(c for c in marks.spill_cells(frame, end) if re.fullmatch(r'[A-Za-z]+\$', labels.get(c, '')))
    if not candidates:
        return {}
    shocked = marks.find_shocked(frame) | marks.halo_cells(frame)
    out = {}
    for cell in candidates:
        if cell in shocked or cell in position_cells:
            continue
        colour, share = marks.end_neighbour_colour(frame, end, cell)
        if colour is None or labels[cell][:-1] != colour or marks.spill_red(frame, end, cell) > END_SPILL_RED:
            continue
        out[cell] = (colour, share)
    return out


class PreTouch:
    """Preflight on the reference frame (before the touch session), then a cheap check of the live frame."""

    def __init__(self, reference_path, review=None, inspector=inspect, route=None, plan_text='', serial=None, badger=None, shocked=(), start_portrait=None, overlay=None, overlay_keep=None, shocked_series=(), allow_marks=(), under=under_marks, sticky=None):
        self.path = Path(reference_path) if reference_path is not None else None
        self.serial = serial   # work order 76 round 2: the serial of the device that gets the input (None: TOS_SERIAL); it decides the device class of a provisional judge answer
        self.review, self.inspector = review, inspector
        self.route = [tuple(p) for p in route] if route else None   # the plan's cells, start first
        self.plan_text = plan_text or ''
        self.letters = plan_letters(plan_text)
        self.rules = None
        self.covered = set()   # crop PNG hashes already covered by a user answer
        self.reference = None
        self._flagged = []
        self.notes = []        # one line per enhanced rune that was accepted as its base colour (the caller logs them)
        self.enhanced_data = None   # directory of the cell classifier; None = the default one
        self.exemplars = None       # state_kinds.Exemplars, built on first use
        # Work order 85: where the BADGE_* reading of a frame comes from. With the real reader it is the node run of inspect(); with an injected inspector (tests)
        # the frames are not the reader's business and no badge is seen unless the test injects a badger.
        self.badger = badger if badger is not None else (badges_of if inspector is _REAL_INSPECT else (lambda frame: _no_badges()))
        self.badge_cells = None     # (accepted, refused) cells of the first capture of this gate: they must not change
        self.badge_last = None
        self.go_end_cells = set()   # work order 89: the GO cell and the END cell seen in any capture of this gate, never their neighbours (kept out of the badge comparison)
        self.shocked = tuple(tuple(c) for c in shocked)   # work order 89: the cells that the plan names as shocked (電擊); each must look shocked, the route enters none
        # Work order 96 (item 1): extra captures (one after the other, `drag.py --shocked-series`) of the same board. A named cell that passes the picture test on at least half of them (and two)
        # is proven shocked although a single capture may hide the lightning or the wash; it still may not be entered and the other checks of _shocked stay.
        self.shocked_series = tuple(shocked_series)
        self.sticky = dict(sticky if sticky is not None else (STICKY_DECLARED or {}))   # work order 127: {(x, y): colour name} of the declared sticky cells (--sticky); judged by _sticky
        self._sticky_worded = None   # pixel hashes of the stored answers that call a rune sticky in free text (read once)
        # Work order 116 round 2: the cells of drag.py --allow-kind purify_mark --allow-cells (the exception rule for marks); empty = every board with the mark is refused.
        self.allow_marks = frozenset(tuple(c) for c in allow_marks)
        self.under = under   # frame -> {cell: the reader's label without the mark}
        self.shocked_proven = None   # the cells proven by the series, read once
        self.badge_now = {}
        self.position_cells = set()   # work order 89: cells inside yellow position brackets seen in any capture of this gate (kept out of the badge comparison)
        # Work order 93 (item 3): a move that starts on a PORTRAIT (起動浮標; drag.py --start-portrait N). The finger goes down on the portrait of slot N and into the top cell of column N-1;
        # the game puts the character rune there (its colour is the card type, the plan letter of that cell). That ONE cell is "replaced": the colour, shield and badge checks that compare
        # the frame with the plan skip it (what lies on it now is not what the plan plays). Every other cell keeps every check.
        self.start_portrait = start_portrait
        self.replaced = {(start_portrait - 1, 0)} if start_portrait else set()
        self.dim_cells = set()   # cells whose badge reading was accepted on the DIMMED board of a buoy move (kept out of the badge comparison)
        # Work order 93 (item 2): a board overlay that animates (drag.py --overlay frost|burn|grid) and the cells that the move uses (the route and the first batch). On a frame where the
        # picture test sees that overlay, a cell that the reader flags and that lies OUTSIDE these cells needs no answer (the overlay hides it, the move never touches it and no first-batch
        # group holds it); a flagged cell INSIDE them must be read by marks.read_cell and agree with the plan letter. Nothing else changes.
        self.overlay = overlay
        self.overlay_keep = set(overlay_keep) if overlay_keep else set()
        # Work order 93 (item 5, issue #8): a position-bracket cell on a badge board is judged over ALL captures of this gate. A capture that reads its badge colour with confidence records it
        # here; a capture that cannot (the bracket pulse hides the badge) is refused at once (work order 107: no pending state; every capture reads the cell by itself).
        self.position_colours = {}   # cell -> the set of confident colours (letters; badge or symbol, work order 107) that any capture of this gate read there
        self._over_grid = set()   # work order 164: the Pandora skulls of this capture as it came (they lie above the green grid; _without_grid)
        self._capture = 'this capture'   # which capture of the gate is judged now (preflight: the reference; veto: the capture before the touch): named in the refusal of a bracket cell
        self.owner = dict(OWNER_CELLS or {})   # work order 160: the runes that the owner set in the app (owner_cells.py), judged by _owner
        self.owner_looks = None   # {cell: owner_cells.Look} of the set cells on the first capture of this gate: a later capture must show nothing new
        self.owner_badges = False   # issue #159, N3: an eye badge was read with confidence on a set cell, on any capture of this gate: a badge board, also when the owner has set every badge rune (_position)

    def _rules(self):
        if self.rules is None:
            sys.path.insert(0, str(PHONE/'tools'))
            import known_states
            try:
                where = dict(run=str(self.path.parent) if self.path else None, turn=self.path.name if self.path else None)
                self.rules = known_states.KnownStates(self.review or known_states.REVIEW, context=judge_store_context(**where), notify=self._note, serial=self.serial)
            except (OSError, ValueError, KeyError, TypeError) as error:
                raise Refused(f'The saved user answers are invalid ({error}). No touch.') from error
            for line in self.rules.skipped_lines():   # work order 62: one bad answer is skipped alone, never the whole store
                print(line, file=sys.stderr)
                self._note(line)
        return self.rules

    def _require(self, full, cells):
        rules = self._rules()
        missing = []
        for x, y, label in cells:
            png = crop_png(full, x, y)
            ok, reason = rules.covered(png)
            if ok:
                self.covered.add(png)
            else:
                missing.append((x, y, label, reason))
        if missing:
            where = '; '.join(f'{x},{y}:{label} ({reason})' for x, y, label, reason in missing)
            cells_arg = ' '.join(f'{x},{y}' for x, y, *_ in missing)
            raise Refused(f'Unknown or special rune without a user answer: {where}. No touch. ' + ASK.format(cells=cells_arg))

    def _read_reference(self):
        import cv2
        import numpy as np
        data = self.path.read_bytes()
        if self.path.suffix.lower() == '.raw':
            import drag
            return drag.raw_frame(data)
        frame = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
        if frame is None:
            raise Refused('Cannot read the reference frame. No touch.')
        return frame

    def known_marks(self, frame, cells):
        """Drop the cells explained by a GO tag or a Pandora skull; raise Refused if the plan does not fit them."""
        import marks
        self._refuse_blocked({(x, y): BLOCK_LABELS[label] for x, y, label in cells if label in BLOCK_LABELS})   # work order 116: the node reader names it
        found = marks.analyse(frame)
        if found.locked and _ABORTS.get(_frame_key(frame)) == 'puzzle_outline':   # issue #194 (review 175, L1): the sure outline alone; the glow of many locked runes reads as `_uncertain`
            raise Refused('The board has locked runes and the gold outline of a shape. The reader of the locked runes does not see a mark that only adds light, so nobody knows which cells the outline has. No touch.')
        if self._over_grid:   # work order 164: a skull lies above the green grid
            found.skulls = set(found.skulls) | self._over_grid
        seen = self._recognise(frame)
        cells = self._owner(frame, cells, found, seen)   # work order 160: the set cells are judged here; the rules below judge the others
        self._flagged = cells
        flagged = {(x, y) for x, y, _ in cells}
        known = set()
        if found.go:
            if not self.route:
                raise Refused('A GO mark is on the board but no plan route was given. No touch.')
            if found.end is None:
                raise Refused(f'GO mark at {found.go} but no END mark was recognised. No touch.')
            if self.route[0] != found.go or self.route[-1] != found.end:
                raise Refused(f'The plan runs {self.route[0]} to {self.route[-1]}; the GO mark is at {found.go} and the '
                              f'END mark at {found.end}. No touch.')
            trust = self._badge_board(frame)   # work order 89: on a badge board the tag and the sparks hide the colour; the plan's colour then stands (see _colour_agrees)
            for cell, tag in ((found.go, True), (found.end, False)):
                if tag:
                    self._colour_agrees(frame, cell, tag=tag, plan_trust=trust)
                else:
                    self._end_cell_agrees(frame, cell, trust)
            known |= {found.go, found.end}
            known |= self._end_neighbours(frame, found.end, cells)   # work order 96: the cells that the END sparks spill on
        frozen_now = self._frozen_seen(seen)   # a frozen rune plays as nothing (never dissolves): its base colour is not needed under a skull
        for cell in (flagged & found.skulls) - frozen_now:
            self._colour_agrees(frame, cell, skull=True)
            known.add(cell)
        known |= self._exception_cells(frame)   # work order 116 round 2: drag.py --allow-kind purify_mark
        known |= self._badges(frame, found, flagged, seen)   # work order 85: the eye badge (race_badge): the base colour, no per-pixel answer, nothing else on the cell
        known |= self._symbol_boards(frame, flagged)   # work order 96 (item 4): a black-and-white board and the cells under the dragon glow, read by their symbols
        known |= self._enhanced(frame, flagged)
        known |= self._frozen(seen, flagged)
        known |= self._iced(frame, seen, flagged, found)  # work order 77: partly iced runes (凍結) play as their base colour
        known |= self._shocked(frame)   # work order 89: named shocked cells, proven by the picture
        known |= self._sticky(frame)   # work order 127: declared sticky cells (--sticky), proven by the picture
        self._sticky_by_answer(frame)   # work order 127: a cell whose pixels a stored answer calls sticky is a stop cell
        known |= self._position(frame, found, flagged, seen)  # work order 77: yellow position brackets are information only
        replaced = flagged & self.replaced
        if replaced:
            known |= replaced
            self._note('start on the portrait of slot %d: cell %d,0 is replaced by the character rune (plan letter %s, the card type); the checks of its own colour, shield and badge are skipped for that cell only'
                       % (self.start_portrait, self.start_portrait - 1, self.letters.get((self.start_portrait - 1, 0), '?')))
        known |= self._kinds(frame, found, flagged, known, seen)
        self._shield_rule(seen)   # work order 74: every glass shield needs the decision of the wave in the plan
        known |= self._rune_states(frame, found, flagged)   # only cells the reader refused need explaining (a frame the reader accepts is unchanged)
        known |= self._overlay_cells(frame, flagged - known, found, seen)
        return [c for c in cells if (c[0], c[1]) not in known]

    def _overlay_cells(self, frame, rest, found, seen):
        """Work order 93 (item 2), review 93 round 1 (H): with an overlay named and SEEN on this frame (marks.find_overlays) EVERY cell of the route and of the first batch (OVERLAY_KEEP)
        must be read by marks.read_cell with confidence and equal the plan letter, whether the reader flagged it or not (the solver reader names a plain WRONG colour on hidden frost cells
        without a flag); GO, END and the replaced portrait cell have their own rules. A cell that fails refuses the move. The flagged cells REST are then explained (they are the reader's
        guesses under the overlay: `Fire#`, `Wood%$`, `Dark+&`); each is named in the note WITH its flag, so the log shows what was taken for an artefact (review 93 M: a real state that
        state_kinds does not recognise would also pass here: first-live-use check). Returns the explained cells. Empty when no overlay was named or it is not seen on THIS frame."""
        if not self.overlay or not self.overlay_keep or self._planned_grid():   # work order 164: with the grid taken out nothing is explained by the grid
            return set()
        import marks
        import overlay_read
        small = _small(frame)
        seen_overlays = marks.typed_overlays(small)
        if self.overlay not in seen_overlays:
            if self.overlay in marks.find_overlays(small):   # review 166, M3
                raise Refused(f'Overlay {self.overlay}: the green grid is at the bright part of its pulse (its edge {marks.overlay_scores(small)["grid_value"]:.0f}). A typed plan takes it up to {marks.GRID_VALUE}: '
                              'the rules for what the haze hides were measured there. Capture again. No touch.')
            return set()
        skip = {tuple(c) for c in (found.go, found.end) if c} | self.replaced
        bad = []
        by_symbol = []
        for cell in sorted(self.overlay_keep - skip, key=lambda c: (c[1], c[0])):
            reading = overlay_read.read_cell(small, *cell)   # work order 104: the hue vote or the symbol; two that differ are no reading
            if reading.letter is None or self.letters.get(cell) != reading.letter:
                why = reading.note if reading.how == 'conflict' else 'frame not readable' if reading.letter is None else f'frame {reading.letter}'
                bad.append(f'{cell[0]},{cell[1]} (plan {self.letters.get(cell, "?")}, {why})')
            elif reading.how == 'symbol':
                by_symbol.append(cell)
        if bad:
            raise Refused(f'Overlay {self.overlay}: a cell of the route or of the first batch that the overlay hides is not read with confidence or differs from the plan: ' + '; '.join(bad)
                          + '. No touch. A typed letter on such a cell proves nothing: plan a route and a first batch on cells that can be read, or HAND.')
        labels = {(x, y): label for x, y, label in self._flagged}
        # Review 93 round 1 (M): a REAL state under the overlay must still stop. A flagged cell on which the state recogniser (state_kinds: glass shield, frozen, iced, sticky, shot ...)
        # is confident is not taken for an artefact: it keeps its own rule (answer and plan proof), so it stays in the list of cells that need one.
        real = {cell for cell in rest if any(k.confident for k in seen.cells.get(cell, []))}
        # Round 2 (commander, strict): on a cell of the route or of the first batch a reader flag is NOT taken for the overlay just because the hue reads the plan letter: the flag may be a
        # state that state_kinds does not know with confidence (no-entry, curse, glow, ice ...). Work order 104 round 2 (review 104): no picture score clears a flag either (a real shield on an
        # enhanced Heart scores as plain; under frost the rim score cannot see a shield; the no-entry template knows Water only): every flag on such a cell refuses; the scores are only text.
        on_route = sorted((c for c in rest if c in self.overlay_keep and c not in skip), key=lambda c: (c[1], c[0]))
        unexplained = []
        for cell in on_route:
            label = labels.get(cell, '?')
            if cell in real:   # the state recogniser is confident of a real state here: the cell keeps its own rule
                kinds = ','.join(sorted({k.state for k in seen.cells.get(cell, []) if k.confident}))
                unexplained.append((cell, label, f'the state recogniser is confident of {kinds} on this cell'))
                continue
            unexplained.append((cell, label, overlay_read.flag_evidence(small, cell, label, seen_overlays)))
        # Work order 104: off the route and the first batch a flag is still taken for the overlay, EXCEPT a shield or a no-entry sign that the picture does not show to be absent (a washed
        # glass shield scores 0.54 to 1.00, plain cells at most 0.47: a score above 0.55 is not plain). Such a state off the route can still dissolve in a later batch.
        for cell in sorted((c for c in rest if c not in self.overlay_keep and c not in real), key=lambda c: (c[1], c[0])):
            letters_in = overlay_read.label_parts(labels.get(cell, '?'))[1] or ''
            for ch in ('+', '%'):
                if ch in letters_in:
                    ok, why = overlay_read.FLAG_TESTS[ch](small, cell[0], cell[1], seen_overlays)
                    if not ok:
                        unexplained.append((cell, labels.get(cell, '?'), why + ' (off the route: a state that dissolves in a later batch can break the wave rule)'))
        if unexplained:
            where = 'a cell of the route or of the first batch' if any(c in self.overlay_keep for c, _, _ in unexplained) else 'a cell off the route'
            raise Refused(f'Overlay {self.overlay}: the reader flags {where}: '
                          + '; '.join(f'{x},{y} flag {label} ({why})' for (x, y), label, why in unexplained)
                          + '. The flag may be a state (no-entry, curse, glow, ice) that the overlay does not explain. No touch. HAND: the commander looks at the cell.')
        if by_symbol:
            self._note(f'overlay {self.overlay}: cell(s) read by the symbol alone (the hue vote cannot read them under the overlay): ' + ' '.join(f'{x},{y}' for x, y in by_symbol))
        explained = set(rest) - real
        if explained:
            self._note(f'overlay {self.overlay} recognised on the frame: every cell of the route and of the first batch reads with confidence and equals the plan; flagged cells taken for the overlay: '
                       + ' '.join(f'{x},{y}:{labels.get((x, y), "?")}' for x, y in sorted(explained, key=lambda c: (c[1], c[0]))))
        return explained

    def _badges(self, frame, found, flagged, seen):
        """Work order 85: the kind race_badge. The reading comes from the node run (phone/badge-runes.js; the rule is data in phone/tools/known-kinds.json).
        Refused: a badge whose colour is not confident (named, with the two candidates), another mark on the same cell, a plan colour that differs, a change of
        the badge cells between two captures of this gate. Accepted: the cell plays as its base colour; one note line says why. Returns the accepted cells."""
        sys.path.insert(0, str(PHONE/'tools'))
        import badge_kind
        import marks
        badges = self.badger(frame)
        self.owner_badges = self.owner_badges or bool(set(badges.accepted) & set(self.owner))
        left_out = self.replaced | set(self.owner)   # work order 160: a set cell plays as the owner says, whatever its badge reads
        if left_out & (set(badges.accepted) | set(badges.refused) | set(getattr(badges, 'unsure', None) or {})):
            drop = lambda m: {c: v for c, v in m.items() if c not in left_out}   # noqa: E731
            badges = badges._replace(accepted=drop(badges.accepted), refused=drop(badges.refused), unsure=drop(getattr(badges, 'unsure', None) or {}))
        accepted = set(badges.accepted)
        unsure = dict(getattr(badges, 'unsure', None) or {})
        # Work order 93 (item 3): the DIMMED board of a buoy move tints every rune dark, so the badge reader's clean-rune envelope refuses every cell ('glow or overlay ... saturation 87 outside
        # 100..192', gods-night/b m396: 30 Water runes with eye badges, 30 refusals). On that board (buoy on the named portrait and the dimmed board, both proven by picture) a refused or unsure
        # reading is accepted as the plan's colour when the ONLY reason is the dimming, the label is a badge reading and the plan letter is the FIRST (best) candidate of the colour vote.
        # A plan letter that is only the second candidate, another reason (skull, GO, END) or another flag stays refused.
        dim_spots = {}
        if self.start_portrait and marks.buoy_dimmed(_small(frame)):
            for cell, (names, why) in {**unsure, **badges.refused}.items():
                labels = [label for x, y, label in self._flagged if (x, y) == cell]
                if 'glow or overlay' in why and not any(k in why for k in ('Pandora skull', 'END mark', 'GO tag')) and all(re.fullmatch(BADGE_FLAG, label) for label in labels) \
                        and self.letters.get(cell) is not None and self.letters.get(cell) == badge_kind.LETTER.get(names.split('/')[0]):
                    dim_spots[cell] = self.letters[cell]
            self.dim_cells |= set(dim_spots)
            if dim_spots:
                badges = badges._replace(refused={c: v for c, v in badges.refused.items() if c not in dim_spots}, unsure={c: v for c, v in unsure.items() if c not in dim_spots})
                unsure = dict(badges.unsure)
                self._note(f'buoy move, dimmed board: {len(dim_spots)} badge cell(s) accepted as the plan colour (the dimming is the only reason of the refusal and the plan letter is the best candidate of the vote): '
                           + ' '.join(f'{x},{y}' for x, y in sorted(dim_spots, key=lambda c: (c[1], c[0]))))
        # Work order 96 (item 3, the unsure badge cell): see _resolve_unsure_badges.
        resolved = self._resolve_unsure_badges(frame, found, badges, unsure)
        symbol_decided = set()
        if resolved:
            badges = badges._replace(accepted={**badges.accepted, **resolved}, refused={c: v for c, v in badges.refused.items() if c not in resolved},
                                     unsure={c: v for c, v in unsure.items() if c not in resolved})
            accepted, unsure = set(badges.accepted), dict(badges.unsure)
        symbol_decided = set(resolved)
        # Work order 89: a cell inside yellow position brackets is a known mark (state position, judged by _position with the plan colour). The brackets pulse and take
        # the badge reading with them (accepted in one capture, a colour vote of 0.63 in the next: 為歌姬獻上喝采 W1 m90, 諸神 W9 m44), so such a cell is no part of the
        # comparison between the captures and a refusal of its badge reading is not raised here. A position cell seen in ANY capture of this gate stays out of both.
        self.position_cells |= set(found.position)
        # Work order 89 (item 6): GO and END on a badge board. The tag hides the colour under it and the END sparks spill on the neighbour cells, so those readings flicker and the
        # badge reader refuses the END cell with its candidates ('Badge?Water/Fire', reason: END mark). When marks.py found GO and END (the route was checked against both before
        # this point) the cells GO and END are no part of the comparison between the captures, and a refused reading of the END cell is accepted as the plan's colour when
        # (review 89 round 2, M4) the board is a badge board, the reason of the refusal is the END mark (the red spikes), the reader flags no other mark on the cell and the
        # plan's letter is one of the candidates. Every other cell, the neighbours of END included, keeps the ordinary rule and is refused when its reading is not sure.
        if found.go and found.end:
            self.go_end_cells |= {tuple(found.go), tuple(found.end)}   # review 89 round 2 (M4): the two marked cells only, never the neighbours
        outside = lambda cell: cell not in self.position_cells and cell not in self.go_end_cells and cell not in self.dim_cells   # noqa: E731
        raw_now = (dict(badges.accepted), set(badges.refused) | set(unsure))   # cell -> colour: a colour that changes between two captures is a change too (review 85 round 2)
        earlier = self.badge_cells
        if self.badge_cells is None:
            self.badge_cells = raw_now
        self.badge_last = raw_now
        self.badge_now = dict(badges.accepted)   # the confident badge colours of THIS capture (work order 89: _position reads them)
        seen_now = ({c: v for c, v in raw_now[0].items() if outside(c)}, {c for c in raw_now[1] if outside(c)})
        first = ({c: v for c, v in self.badge_cells[0].items() if outside(c)}, {c for c in self.badge_cells[1] if outside(c)})
        stopped = _ABORTS.get(_frame_key(frame))
        if stopped and not badges.accepted and not badges.refused and not unsure and (self.position_cells or (earlier is not None and earlier[0])):
            # review 89 round 2 (M1): this holds for the REFERENCE capture too (nothing was compared with it, so the old test did not see it): no cell was read, the badge rule looked at nothing
            # round 3 (L1): a sure outline (ABORT=puzzle_outline) reads no cell either
            raise Refused(f'The cell reader stopped on this capture (ABORT={stopped}: a puzzle outline on the board, or the dim end of a pulsing bracket or glow that looks like one); '
                          'no cell was read, so the badge cells cannot be judged. No touch. Capture again; if it stops again the state is a puzzle outline on a badge board: HAND.')
        if first != seen_now:
            was = set(first[0])
            raise Refused('The eye-badge cells changed between the captures of this gate (first '
                          + (badge_kind.cells_text(was) or 'none') + ', now ' + (badge_kind.cells_text(set(seen_now[0])) or 'none')
                          + (' and refused ' + badge_kind.cells_text(set(badges.refused)) if badges.refused else '') + '). No touch.')
        spots = {}   # GO/END cells (and the neighbours of END) whose refused or unsure badge reading the plan colour covers
        # Work order 93 (item 1): GO or END on this cell is a KNOWN second mark when the route runs from GO to END (known_marks checked that before this point). The badge reader
        # refuses such a cell for the mark itself ('END mark': the red sparks dirty the colour vote; 'GO tag': the white glyph does). It is accepted as the plan's colour when the
        # reason of the refusal is the mark of THAT cell, the reader flags no other mark on it and the plan's letter is one of the two candidate colours. This holds on every
        # board (m377: one eye-badge rune on an ordinary board, END on it, Dark/Fire; the old rule needed 20 badge cells). Review 93 round 1 (M): the sparks spill over the border, but no
        # recorded frame shows a refused NEIGHBOUR of END, so a neighbour keeps the ordinary rule and stays refused when its reading is not sure (the stricter option); only the GO cell and
        # the END cell are accepted on these terms. Nothing else changes: another reason, a plan letter that is no candidate, a second mark on the cell stay refused.
        end_cell = tuple(found.end) if found.end else None
        go_cell = tuple(found.go) if found.go else None
        for cell, (names, why) in sorted({**unsure, **badges.refused}.items(), key=lambda t: (t[0][1], t[0][0])):
            marked = (cell == end_cell and 'END mark' in why) or (cell == go_cell and 'GO tag' in why)
            if marked and cell not in self.position_cells and cell in self.go_end_cells:
                planned = self.letters.get(cell)
                candidates = {badge_kind.LETTER.get(n) for n in names.split('/')}
                labels = [label for x, y, label in self._flagged if (x, y) == cell]
                if any(not re.fullmatch(BADGE_FLAG, label) for label in labels):
                    continue   # not the one case that is known: the ordinary refusal below names it
                if planned is None or planned not in candidates:
                    raise Refused(f'The {"END" if cell == end_cell else "GO"} cell {cell[0]},{cell[1]} has a badge reading {names} ({why}) and the plan colour '
                                  f'{planned or "(none)"} is not one of the candidates. No touch.')
                spots[cell] = planned
        if (self.position_cells | set(spots)) & (set(badges.refused) | set(unsure)):
            hidden = lambda c: c not in self.position_cells and c not in spots   # noqa: E731
            badges = badges._replace(refused={c: v for c, v in badges.refused.items() if hidden(c)}, unsure={c: v for c, v in unsure.items() if hidden(c)})
            unsure = dict(badges.unsure)
        if spots:
            self._note('GO/END on a badge board: ' + ' '.join(f'{x},{y}' for x, y in sorted(spots, key=lambda c: (c[1], c[0])))
                       + ' (the END sparks or the GO tag hide the badge colour): the plan colour is one of the candidates and stands; GO, END and the route are checked')
        if badges.refused:
            where = '; '.join(f'{x},{y}: {names} ({why})' for (x, y), (names, why) in sorted(badges.refused.items(), key=lambda t: (t[0][1], t[0][0])))
            raise Refused(f'Eye badge (race_badge) without a confident base colour or with another mark: {where}. No touch. Ask the user what the rune is '
                          '(phone/tools/ask_user.py) and play the move by hand only under the exception rule; the tools do not guess a colour under a badge.')
        for cell, (names, why) in sorted(unsure.items(), key=lambda t: (t[0][1], t[0][0])):
            # the badge picture is there but its colour is not sure and the old reading of the cell stays: the badge rule does not cover it. A Pandora skull (or a spill) on the
            # cell dirties the vote: the skull rule of known_marks covers it (the plan colour must be the colour under the skull); anything else is refused and named.
            if cell in found.skulls:
                self._colour_agrees(frame, cell, skull=True)
                self._note(f'cell {cell[0]},{cell[1]}: eye badge with a Pandora skull, the colour vote is not sure ({names}: {why}); judged by the skull rule (plan colour = colour under the skull)')
                continue
            raise Refused(f'Eye badge (race_badge) at {cell[0]},{cell[1]} without a confident base colour: {names} ({why}). No touch. Ask the user what the rune is '
                          '(phone/tools/ask_user.py) and play the move by hand only under the exception rule; the tools do not guess a colour under a badge.')
        if not accepted:
            return set(spots) | set(dim_spots)
        rule = badge_kind.policy()
        if not rule.get('accept'):
            raise Refused(f'Eye-badge runes at {badge_kind.cells_text(accepted)}: the policy phone/tools/known-kinds.json does not accept the kind race_badge. No touch.')
        order = lambda c: (c[1], c[0])   # noqa: E731
        skulls = []
        for cell in sorted(accepted, key=order):
            # The badge rule covers the colour and nothing else. Another mark on the cell keeps ITS OWN rule: a state kind of state_kinds.py (glass shield, frozen, iced, sticky, shot)
            # and the position brackets, the GO and END marks are judged on every cell by their own checks in known_marks (answer and plan proof; without them the board is
            # refused, as before). The marks that known_marks judges only on a cell that the reader FLAGGED are not covered by the badge rule: the no-entry sign and the lock glow
            # refuse here; the Pandora skull is checked here the way known_marks checks a flagged skull (the plan colour must be the colour under it).
            marks_here = [name for name, cells in (('no-entry sign', found.noentry), ('lock glow', found.locked)) if cell in cells]
            labels = [label for x, y, label in self._flagged if (x, y) == cell and not (cell in symbol_decided and label.startswith('Badge?'))]   # work order 96: the reader's own `Badge?A/B` is what the symbol decided
            other = marks_here + [f'the reader flags it as {label}' for label in labels]
            if other:
                raise Refused(f'The eye-badge rune at {cell[0]},{cell[1]} carries another mark ({", ".join(other)}): the rule for the badge does not cover it. No touch. '
                              + ASK.format(cells=f'{cell[0]},{cell[1]}'))
            if cell in found.skulls:
                self._colour_agrees(frame, cell, skull=True)
                skulls.append(cell)
            planned = self.letters.get(cell)
            if planned is not None and planned != badges.accepted[cell]:
                raise Refused(f'The plan has {planned} at {cell} but the rune under the eye badge is {badge_kind.WORD[badges.accepted[cell]]}. No touch.')
        if rule.get('user_answer_needed'):
            self._kind_answer('race_badge', accepted, rule['handling'])
        self._note(f'eye badge (race_badge) at {len(accepted)} cell(s) {badge_kind.cells_text(accepted)}: enhanced race rune, plays as its base colour ({rule["handling"]}); '
                   f'no per-pixel user answer needed, the rule is on record ({rule["source_short"]}); the colours were read with confidence; no other mark on these cells')
        return accepted | set(spots) | set(dim_spots)

    def _enhanced(self, frame, flagged):
        """Work order 48: a cell that one frame reads as the electric candidate Water^ is an enhanced rune when the
        classifier calls it enhanced and its mean colour sits on one enhanced signature (enhanced.resolve). It plays as
        that base colour; no per-cell user answer. A different colour in the plan is refused, an uncertain colour stays
        unknown (the user is asked as before)."""
        sys.path.insert(0, str(PHONE/'tools'))
        import enhanced   # lazy: the portable archive reader copies only some modules
        labels = {(x, y): label for x, y, label in self._flagged}
        candidates = [c for c in sorted(flagged) if labels.get(c) == 'Water^']
        if not candidates:
            return set()
        accepted = self._enhanced_notes(frame, candidates)
        for cell, note in accepted.items():
            planned = self.letters.get(cell)
            if planned is not None and planned != note['letter']:
                raise Refused(f'The plan has {planned} at {cell} but the enhanced rune there is {note["name"]}. No touch.')
            line = enhanced.describe(cell, note)
            if line not in self.notes:
                self.notes.append(line)
        return set(accepted)

    def _enhanced_notes(self, frame, candidates):
        """{cell: note} of the CANDIDATES (cells that the node reader calls a glow) that are enhanced runes with a confident base colour (enhanced.resolve). Work order 175: never a plain rune with a light
        over it (rune_light.lit: a sticky or a locked rune)."""
        sys.path.insert(0, str(PHONE/'tools'))
        import cv2
        import enhanced
        import rune_light
        candidates = [cell for cell in candidates if tuple(cell) not in rune_light.lit(_small(frame))]
        native = cv2.resize(frame, (1080, 2340), interpolation=cv2.INTER_NEAREST) if frame.shape == (1170, 540, 3) else frame
        return enhanced.resolve(upscale(frame), candidates, self.enhanced_data, colour=native,
                                exemplars=lambda: self._rules().exemplars_with_base('enhanced'))

    def _owner(self, frame, cells, found, seen, planned=True):
        """Work order 160 (issue #144): the runes that the owner set in the app, on one capture. CELLS: what the node reader flags on it. Refused: a black-and-white board and a dragon board with an
        unread cell; a set cell with a mark that the word of the owner does not cover (owner_cells.MARKS); on a later capture of this gate a label or a mark that the first one did not show; and with a
        finished plan (PLANNED; False: spin_one asks before the search) a plan letter that is not the owner's and a route that enters a cell that it must not touch. The pixels of the cells are compared
        by _owner_pixels. Returns CELLS without the set cells: no rule below judges them again. Without a set cell nothing happens here."""
        if not self.owner:
            return cells
        import owner_cells
        order = owner_cells.in_order(self.owner)
        if self._planned_grid():   # the work orders 160 and 164 on one board: spin_one.take_grid stops before the search, so no such plan comes here
            raise Refused(f'The owner set {owner_cells.text(order)} on a board under the green grid: no board with both was recorded. No touch.')
        board = owner_cells.whole_board(_small(frame), self.owner)
        if board:
            raise Refused(board + '. No touch.')
        looks = self._looks(frame, order, cells, found, seen, [c for c in order if self.owner[c][0] == 'l'])
        marked = owner_cells.refusal(self.owner, looks)
        if marked:
            raise Refused(marked + '. No touch.')
        if self.owner_looks is None:
            self.owner_looks = looks
        first = self.owner_looks
        new = [c for c in order if looks[c].label != first[c].label or set(looks[c].marks) - set(first[c].marks)]
        if new:
            said = lambda look: ' '.join((look.label, *look.marks))   # noqa: E731
            raise Refused('The board changed after planning: the readers say something new about a rune that the owner set: '
                          + '; '.join(f'{x},{y} {said(looks[x, y])} (before: {said(first[x, y])})' for x, y in new) + '. No touch.')
        if planned:
            rows = _board_tokens(self.plan_text)   # the token of the cell itself: `self.letters` is empty for a board with one frozen rune
            plays = {(x, y): rows[y][x] if y in rows else 'no colour' for x, y in order}
            wrong = [c for c in order if plays[c] != owner_cells.NAMES[self.owner[c][0]]]
            if wrong:
                raise Refused('The plan does not play the colour that the owner set: '
                              + '; '.join(f'{x},{y} the plan has {plays[x, y]}, the owner set {owner_cells.NAMES[self.owner[x, y][0]]}' for x, y in wrong) + '. No touch.')
            closed = owner_cells.untouched(self.owner)
            if closed and (self.route is None or set(closed) & set(self.route)):
                raise Refused(f'The owner set {owner_cells.text(closed)} as not to be touched and the plan route {"is not given" if self.route is None else "enters it"}. No touch.')
            self._note(f'runes that the owner set in the app ({owner_cells.line(self.owner)}): the plan plays each as he says'
                       + (f', the route enters none of {owner_cells.text(closed)}' if closed else '') + '; the readers name no mark on them that his word does not cover')
        return [c for c in cells if (c[0], c[1]) not in self.owner]

    def _looks(self, frame, order, cells, found, seen, light=()):
        """Work order 160: {cell: owner_cells.Look} of the cells ORDER on FRAME: what the node reader calls each (CELLS: its flags) and the names of the marks that the readers of the tools see on it. LIGHT: the
        cells that are said to be Light (by the owner, or by the node reader): owner_cells.dimmed knows this colour only."""
        import marks
        import owner_cells
        import state_kinds
        labels = {(x, y): label for x, y, label in cells}
        badges = self.badger(frame)
        doubts = {**(getattr(badges, 'unsure', None) or {}), **badges.refused}
        glowing = [c for c in order if '^' in labels.get(c, '')]
        sparks = end_spill_explained(frame, found.end, cells, position_cells=found.position) if found.go and found.end else {}   # `Light$` next to END: the red sparks and no fire (work order 96)
        known = dict(enhanced=set(self._enhanced_notes(frame, glowing)) if glowing else set(), shocked=marks.find_shocked(frame), lightning=marks.halo_cells(frame),
                     dim={c for c in light if owner_cells.dimmed(_small(frame), c)})
        looks = {}
        for cell in order:
            why = doubts.get(cell, ('', ''))[1]
            if 'END mark' in why and int(marks.spark_scores(frame)[cell[1]][cell[0]]) < marks.SPARK_MIN:
                why = ''   # the red glow of a Heart (work order 96, _resolve_unsure_badges); a real END mark is found.end
            tile = state_kinds.tile(state_kinds.to_board(frame), *cell)
            looks[cell] = owner_cells.Look(labels.get(cell, 'plain'), owner_cells.named(cell, '' if cell in sparks else labels.get(cell, ''), found=found, seen=seen, badge=why,
                                                                                        rim=float(state_kinds.blessed_score(tile)), look=owner_cells.look_of(tile), **known))
        return looks

    def _owner_pixels(self, live):
        """Work order 160: the word of the owner is about the picture that he saw. Each set cell of the LIVE capture shows exactly the pixels of the planning capture, on every board. (On an ordinary
        board the comparison of spin_one asks this of the whole board. It asks less next to the GO tag and the END mark (marked_board.check: up to 1,200 changed pixels are the same rune there) and on
        a board with sticky or shocked cells (drag.changed_cells: up to 2,025 in each cell).)"""
        if not self.owner:
            return
        import marks
        import owner_cells
        if self.reference is None:
            raise Refused(f'The owner set runes at {owner_cells.text(self.owner)} and there is no planning capture to compare with. No touch.')
        before, now = marks.board(_small(self.reference)), marks.board(_small(live))
        moved = {c: int((marks.cell_of(before, *c) != marks.cell_of(now, *c)).any(axis=2).sum()) for c in owner_cells.in_order(self.owner)}
        if any(moved.values()):
            raise Refused('The board changed after planning: a rune that the owner set does not show the pixels of the planning capture ('
                          + '; '.join(f'{x},{y}: {n} of 8100 changed' for (x, y), n in moved.items() if n) + '). His word is about that picture. No touch.')

    def _rune_states(self, frame, found, flagged):
        """Work order 44: cells under a no-entry sign (state no_solvable) or a lock glow (state locked) need no per-pixel
        answer when the plan obeys the rule of the state. The plan text is the proof, not the caller's word."""
        known = set()
        if found.noentry and flagged & set(found.noentry):
            colours = sorted(set(found.noentry.values()))
            text = self.plan_text or ''
            for colour in colours:   # work order 127 (issue #6): only as far as the stored answer says (the colour and the handling)
                ok, reason = noentry_answered(colour, rules=self._rules())
                if not ok:
                    where = ' '.join(f'{x},{y}' for x, y in sorted((c for c, n in found.noentry.items() if n == colour), key=lambda c: (c[1], c[0])))
                    raise Refused(f'A {colour} rune under a no-entry sign at {where}: {reason}. No touch. ' + ASK_KIND.format(cells=where.split(' ')[0], state='no_solvable'))
            marker = re.search(r'^\[TOS\] NO_SOLVABLE=(\S+)', text, re.M)
            named = marker[1].split(',') if marker else []
            result = re.search(r'^\[TOS\] NO_SOLVABLE_RESULT=(\S+) ok\s*$', text, re.M)
            proven = result[1].split(',') if result else []
            if any(c not in named or f'{c}:0' not in proven for c in colours):
                first_only = re.search(r'^\[TOS\] FIRST_WAVE_NO=', text, re.M) and not marker
                raise Refused(f'A no-entry sign blocks {",".join(colours)}: the plan must carry NO_SOLVABLE= for it and NO_SOLVABLE_RESULT={colours[0]}:0 ok (the colour dissolves in NO batch of the plan). '
                              + ('FIRST_WAVE_NO= alone is not enough (owner decision of 2026-12-22): a group of the blocked colour could still form in a later batch, and the plan would count on runes '
                                 'that cannot dissolve. ' if first_only else '') + f'Plan again with --no-solvable={",".join(c[0].lower() if c != "Wood" else "g" for c in colours)}. No touch.')
            after = {}
            for m in re.finditer(r'^\[TOS\] BOARD_AFTER_ROW([0-4])=(.*)$', text, re.M):
                for x, v in enumerate(m[2].split(',')):
                    after[(x, int(m[1]))] = v.strip().rstrip('!^%+&$*#~')
            first = re.search(r'^\[TOS\] FIRST_WAVE_CLEARED=(.*)$', text, re.M)
            if len(after) != 30 or first is None:
                raise Refused('The plan log lacks BOARD_AFTER_ROW or FIRST_WAVE_CLEARED, so a blocked rune in the first batch cannot be excluded. No touch.')
            for p in first[1].split():
                x, y = map(int, p.split(','))
                if after[(x, y)] in colours:
                    raise Refused(f'The plan clears a blocked {after[(x, y)]} rune in the first batch at {x},{y}. No touch.')
            for cell in set(found.noentry) & flagged:
                self._colour_agrees(frame, cell)
                known.add(cell)
        if found.locked:   # work order 175: flagged or not (the node reader calls a locked Fire rune, and some locked Water and Light ones, a plain rune)
            counted = re.search(r'^\[TOS\] AVOID_CLEAR_RESULT=\S+ locked_cleared=(\d+) ', self.plan_text or '', re.M)
            if not counted:
                raise Refused('Locked runes are on the board: the plan must avoid clearing them (--avoid-clear) and report the count '
                              '(AVOID_CLEAR_RESULT). No touch.')
            if int(counted[1]) > LOCKED_CLEAR_LIMIT:   # work order 127 (owner decision 2026-12-22, issue #16)
                raise Refused(locked_refusal(int(counted[1])) + ' No touch.')
            import marks
            for cell, name in sorted(found.locked.items(), key=lambda t: (t[0][1], t[0][0])):   # the colour of the saved rune that lies below the glow (rune_light.py): the median hue calls a locked Heart Dark
                planned = self.letters.get(cell)
                if planned is not None and planned != marks.LETTERS[name]:
                    raise Refused(f'The plan has {planned} at {cell} but the locked rune there is {name}. No touch.')
            known |= set(found.locked) & flagged
        return known

    def _kind_exemplars(self):
        """state_kinds.Exemplars: the saved examples plus the crops of the user's answers (a user answer teaches the kind)."""
        if self.exemplars is None:
            import state_kinds
            self.exemplars = state_kinds.Exemplars(lambda: {state: self._rules().exemplars(state) for state in state_kinds.KINDS})
        return self.exemplars

    def _note(self, line):
        if line not in self.notes:
            self.notes.append(line)

    def _kind_answer(self, state, cells, expect):
        """The saved handling of STATE; Refused unless a user answer exists and it is EXPECT (None: any given handling)."""
        handling, reason = self._rules().kind_handling(state)
        where = ' '.join(f'{x},{y}' for x, y in sorted(cells))
        if handling is None:
            raise Refused(f'Rune state {state} at {where}: {reason}. No touch. ' + ASK_KIND.format(cells=where.split(' ')[0], state=state))
        if expect is not None and handling != expect:
            raise Refused(f'Rune state {state} at {where}: the user answered the handling "{handling}", but this check only knows '
                          f'"{expect}". No touch.')
        return handling

    def _stop_route(self, stop):
        """STOP {(x, y): state}: cells where a touch stops the move. The route must not start on, pass through or end on
        one, except that it may end on one the plan marks electric (`^`) or lists in STOP_END_OK."""
        if self.route is None:
            raise Refused('Cells where a touch stops the move are on the board (' + ', '.join(f'{x},{y} {s}' for (x, y), s in sorted(stop.items()))
                          + ') but no plan route was given. No touch.')
        suffix, allowed = plan_suffixes(self.plan_text), stop_end_ok(self.plan_text)
        last = len(self.route) - 1
        for i, cell in enumerate(self.route):
            if cell not in stop:
                continue
            if i == last and i > 0 and ('^' in suffix.get(cell, '') or cell in allowed):
                continue
            how = 'starts on' if i == 0 else 'ends on' if i == last else 'passes through'
            raise Refused(f'The plan route {how} the {stop[cell]} cell {cell[0]},{cell[1]}: a touch stops the move there. '
                          + ('A route may end on it only if the plan marks the cell electric (^ in BOARD_ROW) or has STOP_END_OK=%d,%d. ' % cell if i == last else '')
                          + 'No touch.')

    def _recognise(self, frame):
        """state_kinds.recognise(frame) (the saved examples and the user's answers are the exemplars); Refused when the frame cannot be read."""
        import state_kinds
        try:
            return state_kinds.recognise(frame, self._kind_exemplars())
        except (OSError, ValueError, KeyError, cv2_error()) as error:
            raise Refused(f'Cannot read the rune states of the board ({error}). No touch.') from error

    @staticmethod
    def _frozen_seen(seen):
        return frozen_seen(seen)

    def _frozen(self, seen, flagged):
        """Work order 73: accept the frozen cells of the frame. Needs the user's answer (handling MOVABLE_HANDLING) and a plan that
        proves that no frozen rune dissolves in any batch (module docstring). Returns the set of accepted frozen cells."""
        cells = self._frozen_seen(seen)
        if not cells:
            return set()
        where = ' '.join(f'{x},{y}' for x, y in sorted(cells, key=lambda c: (c[1], c[0])))
        self._kind_answer('frozen', cells, MOVABLE_HANDLING)
        text = self.plan_text or ''
        planned = re.search(r'^\[TOS\] FROZEN_CELLS=(\S.*?)(?: \(|$)', text, re.M)
        listed = {tuple(map(int, p.split(','))) for p in planned[1].split()} if planned else set()
        missing = sorted(cells - listed, key=lambda c: (c[1], c[0]))
        if missing:
            raise Refused('Frozen runes at ' + where + ' but the plan does not treat '
                          + ' '.join(f'{x},{y}' for x, y in missing) + ' as frozen (no FROZEN_CELLS= entry): it could dissolve them. '
                          'Plan again with the frozen cells marked (turn.py and spin_one.py do it). No touch.')
        result = re.search(r'^\[TOS\] FROZEN_RESULT=frozen:(\d+)/(\d+) ok\s*$', text, re.M)
        if result is None or result[1] != result[2] or int(result[2]) < len(cells):
            raise Refused('Frozen runes at ' + where + ': the plan log lacks FROZEN_RESULT=frozen:n/n ok (no frozen rune in any group of any batch). No touch.')
        after = {}
        for m in re.finditer(r'^\[TOS\] BOARD_AFTER_ROW([0-4])=(.*)$', text, re.M):
            for x, v in enumerate(m[2].split(',')):
                after[(x, int(m[1]))] = v.strip()
        first = first_batch(text)
        if len(after) != 30 or first is None:
            raise Refused('Frozen runes at ' + where + ': the plan log lacks BOARD_AFTER_ROW or FIRST_WAVE_CLEARED, so a frozen rune in the first batch '
                          'cannot be excluded. No touch.')
        carried = {c for c, v in after.items() if v.startswith('Frozen')}
        if len(carried) != int(result[2]):
            raise Refused(f'Frozen runes at {where}: the plan log shows {len(carried)} Frozen cells after the drag but {result[2]} frozen runes. No touch.')
        hit = sorted(carried & first, key=lambda c: (c[1], c[0]))
        if hit:
            raise Refused('The plan clears a frozen rune in the first batch at ' + ' '.join(f'{x},{y}' for x, y in hit) + '. No touch.')
        for x, y in sorted(cells, key=lambda c: (c[1], c[0])):
            detail = next(s.detail for s in seen.cells[(x, y)] if s.state == 'frozen')
            self._note(f'cell {x},{y}: frozen ({detail}); the user answered frozen ({MOVABLE_HANDLING}); the plan lists it in FROZEN_CELLS and '
                       f'no frozen rune is in any group of any batch (FROZEN_RESULT ok)')
        return cells

    def _user_kind_handling(self, state):
        """(handling, reason) of the answers for STATE (work order 79). Every check "is there an answer for this state" (iced, position, frozen, blessed,
        sticky and the other stop states, thorn, covered cells, enhanced and the marks of turn.py) reads through the ONE gate: KnownStates.kind_handling
        (and `covered`, board_answers.recent). That gate takes the user's answers and, only where judge-policy.json says so (device class, model,
        threshold), a PROVISIONAL judge answer. Before work order 79 this method read the user's answers only (work order 77 round 2, L5); on a
        real phone only a plain `normal` answer with the right colour can count (judge_store.decide). The name is kept for the callers and the tests."""
        return self._rules().kind_handling(state)

    def _other_mark(self, cell, found, allowed='', frame=None):
        """Why the rune at CELL carries another mark than the one that is judged (work order 77 round 2, M2), or None: a Pandora skull, or a reader flag
        (thorn, curse, weathered, fiery position ...) that is not ALLOWED (a regular expression for the whole label, e.g. the `+` that the reader reads from ice)."""
        import marks
        if cell in found.skulls or (frame is not None and cell in found.position and marks.skull_in_bracket(frame, *cell)):   # the corner block of a bracket hides part of a skull
            return 'a Pandora skull'
        for x, y, label in self._flagged:
            if (x, y) == cell and not (allowed and re.fullmatch(allowed, label)):
                return f'the reader flags it as {label}'
        return None

    def _iced(self, frame, seen, flagged, found):
        """Work order 77: accept the partly iced runes (state iced, 凍結) of the frame: the user answered the state with a handling that lets the rune dissolve
        and the plan's colour at the cell is the colour of the visible top. Looked for on EVERY cell (the reader calls such a rune `Fire+` or ordinary).
        Round 2: a look between iced and frozen (unclear_ice) refuses; so does an iced rune that carries another mark (skull, another reader flag).
        Returns the set of accepted cells; Refused otherwise."""
        unclear = unclear_ice_seen(seen)
        if unclear:
            where = ' '.join(f'{x},{y}' for x, y in sorted(unclear, key=lambda c: (c[1], c[0])))
            raise Refused(f'Ice at {where} is neither clearly iced (the rune shows on top) nor clearly frozen (the full crystal): the look is not known, the cell may be a frozen rune. '
                          'No touch. Ask the user what it is (phone/tools/ask_user.py).')
        cells = iced_seen(seen)
        if not cells:
            return set()
        where = ' '.join(f'{x},{y}' for x, y in sorted(cells, key=lambda c: (c[1], c[0])))
        handling, reason = self._user_kind_handling('iced')
        if handling is None:
            raise Refused(f'Rune state iced at {where}: {reason}. No touch. ' + ASK_KIND.format(cells=where.split(' ')[0], state='iced'))
        if handling not in ICED_HANDLINGS:
            raise Refused(f'Rune state iced at {where}: the user answered the handling "{handling}", but an iced rune can be dissolved; this check knows '
                          f'{" / ".join(ICED_HANDLINGS)}. No touch.')
        for cell in sorted(cells, key=lambda c: (c[1], c[0])):
            other = self._other_mark(cell, found, r'[A-Za-z]+\+')
            if other:
                raise Refused(f'The iced rune at {cell[0]},{cell[1]} carries another mark ({other}): the answer for iced does not cover it. No touch. ' + ASK.format(cells=f'{cell[0]},{cell[1]}'))
            self._colour_agrees(frame, cell, iced=True)
            detail = next(s.detail for s in seen.cells[cell] if s.state == 'iced')
            self._note(f'cell {cell[0]},{cell[1]}: {detail}; the user answered iced ({handling}); {ICED_NOTE}')
        return cells

    def _stop_answer(self, state, cells):
        """The user's answer for a stop state (sticky, shot) must be "do not touch". Work order 127 (owner decision 5 of 2026-12-22): for STICKY the handling is always "do not touch": stored
        answers that name sticky with the handling normal (alone, or next to a "do not touch" answer) are read as "do not touch", with one note line; the stored answers are not edited."""
        if state == 'sticky':
            rules = self._rules()
            keys = [k for k in rules.by_state if k[1] == ('sticky',)]
            given = set().union(*(rules.by_state[k] for k in keys), set())
            if keys and not any(k in rules.conflicts for k in keys) and ORDINARY_HANDLING in given and given <= {'do not touch', ORDINARY_HANDLING}:
                self._note('rune state sticky: a stored answer has the handling "normal (no special rule)"; the tools read every sticky answer as "do not touch" (owner decision of 2026-12-22)')
                return 'do not touch'
        return self._kind_answer(state, cells, 'do not touch')

    def _sticky(self, frame):
        """Work order 127 (issue #3): the declared sticky cells of this move (STICKY_DECLARED: --sticky of spin.sh; turn.py uses sticky_gate). The operator named the KIND from the enemy text; the cells
        and their colours were read from the planning capture (marks.sticky_look, marks.sticky_colour). On THIS capture: every declared cell has the glow haze, no other cell has it, no declared
        cell looks shocked (the white test or lightning: that is another kind with another rule), the ring of each still names the planned colour, the plan letter is that colour, the user answered
        sticky, and the route never enters one of the cells (a touch stops the move: no start, no pass, no end). Returns the cells (they need no per-pixel answer). Replay-proven only (arena-1214
        b4w5 and b5w5, relic-run of 2026-12-09); NOT proven on the phone."""
        import owner_cells
        text = lambda cells: ' '.join(f'{x},{y}' for x, y in sorted(cells, key=lambda c: (c[1], c[0])))   # noqa: E731
        cells, route = set(self.sticky), set(self.route or ())
        worn = {cell: colour for cell, colour in owner_cells.weathered(_small(frame)).items() if cell not in self.owner}   # issue #177: a touch on a weathered rune stops the move
        entered = set(worn) & route | set(owner_cells.crossed(_small(frame), route))
        if entered:
            raise Refused(f'The route enters weathered rune(s) {text(entered)} (the white crack, 風化): the game stops the move at a touch. No touch.')
        if worn and cells:   # the stop cells of the plan are these runes: turn.sticky_marks takes no board with sticky and weathered ones
            if worn != self.sticky:
                raise Refused(f'The weathered runes on {self._capture} are not the stop cells of the plan: {text(worn)}, planned {text(cells)}. Plan again from a new capture. No touch.')
            for cell, colour in worn.items():
                if self.letters.get(cell) not in (None, owner_cells.LETTER[colour]):
                    raise Refused(f'The plan has {self.letters[cell]} at {cell} but the weathered rune there is {colour}. No touch.')
            if self.route is None:
                raise Refused(f'Weathered runes at {text(cells)} but no plan route was given. No touch.')
            self._note(f'weathered runes {text(cells)}: each shows the saved look of its colour, the route enters none of them')
            return cells
        if not self.sticky:
            return set()
        import marks
        if len(cells) > marks.STICKY_MAX:
            raise Refused(f'{len(cells)} sticky cells declared, at most {marks.STICKY_MAX} (2 per wave were seen). No touch.')
        self._stop_answer('sticky', cells)
        look = marks.sticky_look(frame)
        lacking = cells - set(look)
        if lacking:
            raise Refused(f'Declared sticky but no glow haze on {self._capture}: {text(lacking)}. The cells of a sticky wave are read from the picture: plan again from a new capture. No touch.')
        extra = set(look) - cells
        if extra:
            raise Refused(f'Cells with the glow haze that the plan does not treat as sticky: {text(extra)}. Plan again from a new capture. No touch.')
        shocked = (marks.find_shocked(frame) | set(marks.halo_cells(frame))) & cells
        if shocked:
            raise Refused(f'Declared sticky but the cell looks SHOCKED (white with blue lightning) on {self._capture}: {text(shocked)}. A shocked rune has another rule (--dissolve-later, --shocked-series). No touch. HAND.')
        for cell in sorted(cells, key=lambda c: (c[1], c[0])):
            colour, why = marks.sticky_colour(frame, *cell)
            if colour != self.sticky[cell]:
                raise Refused(f'The sticky cell {cell[0]},{cell[1]} was planned as {self.sticky[cell]} but on {self._capture} its ring reads {colour or "no colour"} ({why}). No touch.')
            planned = self.letters.get(cell)
            if planned is not None and planned != marks.LETTERS[colour]:
                raise Refused(f'The plan has {planned} at {cell} but the rune under the sticky glow is {colour}. No touch.')
        if self.route is None:
            raise Refused(f'Sticky cells at {text(cells)} but no plan route was given. No touch.')
        entered = cells & set(self.route)
        if entered:
            raise Refused(f'The route enters sticky cell(s) {text(entered)} (a touch on a sticky rune stops the move; start, pass and end are all a touch). No touch.')
        self._note(f'sticky cells {text(cells)}: declared by the operator (--sticky, the enemy text), each shows the glow haze and none looks shocked, the ring colours are the plan colours ('
                   + ', '.join(f'{x},{y} {self.sticky[(x, y)]}' for x, y in sorted(cells, key=lambda c: (c[1], c[0]))) + '), the user answered sticky (do not touch), the route enters none of them')
        return cells

    def _sticky_by_answer(self, frame):
        """Work order 127 (owner decision 5 of 2026-12-22): a cell whose exact pixels have a stored user answer that calls the rune sticky in FREE TEXT ("sticky.", "same as sticky": such answers are held,
        they open no rule) is treated as a sticky cell: the route must not enter it. Nothing is accepted by this: the cell still needs what it needed before."""
        if self._sticky_worded is None:
            self._sticky_worded = sticky_worded(self.review)
        if not self._sticky_worded:
            return
        import hashlib
        b = layout.load().board()
        full = upscale(frame)
        hit = {}
        for y in range(5):
            for x in range(6):
                top, left, cell = b['top'] + b['cell'] * y, b['left'] + b['cell'] * x, b['cell']
                if hashlib.sha256(full[top:top + cell, left:left + cell].tobytes()).hexdigest() in self._sticky_worded:
                    hit[(x, y)] = 'sticky (a stored answer of the user calls these pixels sticky)'
        if hit:
            if self.route is None or set(hit) & set(self.route):
                raise Refused('A stored user answer calls the rune at ' + ' '.join(f'{x},{y}' for x, y in sorted(hit)) + ' sticky; the tools treat it as sticky, do not touch (owner decision of '
                              '2026-12-22), and the route ' + ('is not given' if self.route is None else 'enters it') + '. No touch.')
            self._note('cell ' + ' '.join(f'{x},{y}' for x, y in sorted(hit)) + ': a stored user answer calls these pixels sticky: treated as sticky, do not touch (owner decision of 2026-12-22); the route keeps out')

    def _shocked(self, frame):
        """Work order 89 (item 5): the cells that the plan names as shocked (the enemy skill names 電擊; --shocked of drag.py, up to SHOCKED_MAX). Each named cell must LOOK
        shocked on this frame (marks.find_shocked: white with blue lightning), no recognised shocked cell may stay unnamed, and the route enters none of them (a touch on a
        shocked rune stops the move). Anything else is refused and named: unknown animation stays refused. Returns the named cells (they need no user answer).
        Replay-proven only (frames of 2026-12-14 and 2026-12-15); never sent as a move with this many cells (see the report of work order 89)."""
        import marks
        if not self.shocked:
            return set()   # an unnamed shocked cell is judged by the ordinary rules (the reader flags it, the user's answer is needed): nothing changes
        if len(self.shocked) > SHOCKED_MAX:
            raise Refused(f'{len(self.shocked)} shocked cells named, at most {SHOCKED_MAX}. No touch.')
        seen = marks.find_shocked(frame)
        scores = marks.shock_scores(frame)
        named = marks.shocked_named(frame, list(self.shocked))   # one frame: the white test only (review 96 round 1: the lightning proves a cell only over a series)
        proven = set()
        if self.shocked_series:
            self._series_on_this_board(frame)   # every capture of the series is the board of THIS frame (else Refused)
            if self.shocked_proven is None:
                self.shocked_proven = marks.series_proven(marks.shocked_series(self.shocked_series, list(self.shocked)))
            proven = self.shocked_proven
        lacking = [c for c in self.shocked if c not in named and c not in proven]
        if lacking:
            halo = marks.halo_scores(frame)
            raise Refused('Named as shocked but not recognised as shocked on this frame: ' + '; '.join(
                f'{x},{y} (white {scores[x, y][0]:.2f}, blue {scores[x, y][1]:.2f}, lightning {halo[x, y][0]:.2f} in {halo[x, y][1]} corners)' for x, y in lacking)
                          + f'. The limits are white {marks.SHOCK_WHITE} and blue {marks.SHOCK_BLUE}. '
                          + 'A series of 6 to 8 captures of this board (drag.py --shocked-series, taken in this run after the last move) proves a cell by its lightning: '
                          + f'{marks.SHOCK_ARC_SHARE} of the corner zone in {marks.SHOCK_ARC_CORNERS} corners on half of them. Unknown animation stays refused. No touch.')
        unnamed = sorted(seen - set(self.shocked), key=lambda c: (c[1], c[0]))
        if unnamed:
            raise Refused('Cells that look shocked and are not named: ' + ' '.join(f'{x},{y}' for x, y in unnamed) + '. Name them with --shocked ONLY when the picture shows a shocked rune there; a white beam or outline can look like it: then HAND. No touch.')
        if self.route:
            entered = [c for c in self.shocked if c in set(self.route)]
            if entered:
                raise Refused('The route enters shocked cell(s) ' + ' '.join(f'{x},{y}' for x, y in entered) + ' (a touch on a shocked rune stops the move). No touch.')
        self._note('shocked cells ' + ' '.join(f'{x},{y}' for x, y in sorted(self.shocked, key=lambda c: (c[1], c[0])))
                   + ': named by the plan, each looks shocked (white with blue lightning'
                   + ''.join(f'; {x},{y} by its lightning only' for (x, y), how in sorted(named.items(), key=lambda kv: (kv[0][1], kv[0][0])) if how == 'halo')
                   + ''.join(f'; {x},{y} proven by a series of {len(self.shocked_series)} captures' for (x, y) in sorted(proven & (set(self.shocked) - set(named)), key=lambda c: (c[1], c[0])))
                   + '), the route enters none of them; they flicker and are left out of the board comparison')
        return set(self.shocked)

    def _series_on_this_board(self, frame):
        """Review 96 round 1 (M): the captures of --shocked-series must be of the board that is played. Every capture equals this frame on every cell that is not named (the tolerant
        compare of the gate, the named cells left out); one that does not is Refused with the cells (a series of another move or another board proves nothing). Fails closed: a frame that
        cannot be compared refuses too."""
        import drag
        small = _small(frame)
        for number, capture in enumerate(self.shocked_series, 1):
            try:
                changed = drag.changed_cells(drag.board(small), drag.board(capture), tuple(self.shocked))
            except (ValueError, drag.GuardRefusal, cv2_error()) as error:
                raise Refused(f'Shocked series: capture {number} cannot be compared with the board ({error}). No touch.') from error
            if changed:
                raise Refused(f'Shocked series: capture {number} of {len(self.shocked_series)} is not of the board that is played (cells that are not named differ: '
                              + ' '.join(f'{x},{y}' for x, y in sorted(changed, key=lambda c: (c[1], c[0]))[:8]) + '). Take the series again in this run, after the last move, of the same board. No touch.')

    def _position(self, frame, found, flagged, seen):
        """Work order 77: accept the runes inside yellow position brackets (state position): the user's answer (handling normal) exists and the plan's colour
        at the cell is the colour of the rune inside. Looked for on EVERY cell. Round 2: the rune inside is judged as usual: a rune with another mark
        (skull, any reader flag) is not covered by the answer. Returns the set of accepted cells; Refused otherwise."""
        cells = set(found.position)
        gone = set(self.position_colours) - cells   # work order 107 (review 107, Low): a bracket read on an earlier capture of this gate that this capture does not show is no longer judged by anyone
        if gone:
            raise Refused('The position bracket at ' + ' '.join(f'{x},{y}' for x, y in sorted(gone, key=lambda c: (c[1], c[0]))) + f' was on an earlier capture of this gate and is not on {self._capture}: '
                          'the board is not the one that was read. No touch. Capture again.')
        if not cells:
            return set()
        where = ' '.join(f'{x},{y}' for x, y in sorted(cells, key=lambda c: (c[1], c[0])))
        handling, reason = self._user_kind_handling('position')
        if handling is None:
            raise Refused(f'Rune state position at {where}: {reason}. No touch. ' + ASK_KIND.format(cells=where.split(' ')[0], state='position'))
        if handling != ORDINARY_HANDLING:
            raise Refused(f'Rune state position at {where}: the user answered the handling "{handling}", this check only knows "{ORDINARY_HANDLING}". No touch.')
        badge_board = bool(self.badge_now or (self.badge_cells and self.badge_cells[0]) or self.owner_badges)   # a board on which eye badges were read in any capture of this gate
        for cell in sorted(cells - set(self.owner), key=lambda c: (c[1], c[0])):   # work order 160: a set cell is the word of the owner; _owner has judged what else is on it
            iced = cell in iced_seen(seen)   # an iced rune inside brackets: the reader's `+` is its ice, its colour is read from the visible top
            allowed = r'[A-Za-z]+\+' if iced else ''
            if badge_board:
                # work order 93: on a badge board the reader's label `Badge?Water/Dark` of a bracket cell is the badge reading whose colour vote is not sure (the pulse), not another mark:
                # the cell is judged below by the colours that THIS capture reads with confidence (work order 107: the badge colour or the symbol in the middle of the rune).
                allowed = f'(?:{allowed})|(?:{BADGE_FLAG})' if allowed else BADGE_FLAG
                if not any(k.state in ('blessed', 'frozen') and k.confident for k in seen.cells.get(cell, [])) and self._rim_plain(frame, cell):
                    # the glow of the bracket makes the reader's colour mean a `+` (Dark+, gods-night/b m190 and m210 at 5,4) on a rune that the state recogniser does not call a glass shield
                    # (or frozen); a recognised shield or frozen rune stays another mark and refuses. Work order 107: the rim of the cell must also look plain to the shield picture test
                    # (0.07 to 0.20 on the 19 W1 captures, real shields 0.54 to 1.00): a `+` on a rim that looks like glass is another mark.
                    allowed = f'(?:{allowed})|(?:[A-Za-z]+[+])'
            other = self._other_mark(cell, found, allowed, frame)
            if other:
                raise Refused(f'The rune inside the position brackets at {cell[0]},{cell[1]} carries another mark ({other}): the answer for position does not cover it. No touch. '
                              + ASK.format(cells=f'{cell[0]},{cell[1]}'))
            if iced:
                self._colour_agrees(frame, cell, iced=True)
                continue
            if badge_board:
                # review 89 round 2 (H1): on a badge board the hue of marks.py is wrong under a bracket (Water read as Light) in some phases, so it must not judge the cell.
                # Work order 107 (issue #8): the colour is read on EVERY capture of the gate by the badge colour or by the symbol of the rune (_bracket_colour); the brackets pulse, the symbol follows the pulse less.
                self._bracket_colour(frame, cell, self.badge_now.get(cell))
                continue
            self._colour_agrees(frame, cell, iced=False)   # the hue judges first (its refusals read as before)
            self._symbol_vetoes(frame, cell)
        self._note(f'position brackets at {where}: the user answered position (normal); {POSITION_NOTE}')
        return cells

    def _rim_plain(self, frame, cell):
        """Work order 107: True when the glass-shield picture test (state_kinds.blessed_score of the cell tile) sees no glass at the rim: at most POSITION_SHIELD_MAX."""
        import state_kinds
        try:
            return state_kinds.blessed_score(state_kinds.tile(state_kinds.to_board(frame), *cell)) <= POSITION_SHIELD_MAX
        except (ValueError, KeyError, IndexError):
            return False   # a tile that cannot be scored is no proof of a plain rim: the `+` stays another mark

    def _symbol_vetoes(self, frame, cell):
        """Work order 107: on a board WITHOUT badges the hue judges a bracket cell as before; a CHECKED symbol reading (symbol_runes.read_checked) that names another colour than the plan's refuses
        it. A symbol that does not read (weak, or the Dark/Heart symmetry cue says no) says nothing here."""
        import symbol_runes
        name, sim, margin, _ = symbol_runes.read_checked(frame, *cell)
        planned = self.letters.get(cell)
        if name is not None and planned is not None and planned != symbol_runes.NAME_LETTER[name]:
            raise Refused(f'The plan has {planned} at {cell} but the symbol of the rune inside the position brackets is {name} (similarity {sim:.2f}, margin {margin:.2f}). No touch.')

    def _bracket_colour(self, frame, cell, badge):
        """Work order 107 (issue #8): the colour of the rune inside yellow position brackets on a BADGE board, read on THIS capture and on every capture of the gate (the reference and the capture
        before the touch). The hue of marks.py is no SOURCE here (the glow of the bracket turns an enhanced Water rune Light: gods-night/b m44), but it can VETO. Two sources, each with its own limits:
        the badge colour (BADGE_CELLS of the reader, `badge`) and the SYMBOL in the middle of the rune (symbol_runes.read_checked: similarity 0.70, margin 0.40, and the symmetry cue for Dark and Heart).
        The brackets pulse (the badge vote falls under 0.7 in the dim phase: `Badge?Water/Dark`, m150 and m170); the symbol follows the pulse less (0.84 to 1.00 on the recorded W1 captures, 0.86 to 1.00 on the seven sends).
        A capture passes the cell when at least one source names a colour, no source names another, the colours of all captures of this gate are the same and the plan letter is that colour.
        Work order 107 round 2 (review 107, Medium: the symbol must not decide alone): (1) when the reader's label of the cell is `Badge?A/B` the symbol must be one of the two candidates (the rule of
        order 96, `_resolve_unsure_badges`); (2) a symbol that is the ONLY source and names Dark or Heart also needs the rim hue cue of order 103 (`symbol_runes.glow_cell`: enough rim pixels, a Heart has no
        Dark-band rim, a Dark has one); (3) a hue of marks.py (`read_cell`: 85 percent of the saturated pixels) that names another colour than the one read refuses the cell.
        A capture that no source reads is refused (capture again: a raw capture takes about 0.55 s, a png about 1.24 s); nothing is taken from another capture for this one."""
        import marks
        import symbol_runes
        if str(PHONE/'tools') not in sys.path:
            sys.path.insert(0, str(PHONE/'tools'))
        import badge_kind
        word = badge_kind_word
        symbol, sim, margin, why = symbol_runes.read_checked(frame, *cell)
        symbol = symbol_runes.NAME_LETTER[symbol] if symbol else None
        sources = {name: letter for name, letter in (('eye badge', badge), ('symbol', symbol)) if letter}
        where = f'{cell[0]},{cell[1]}'
        if len(set(sources.values())) > 1:
            raise Refused(f'The rune inside the position brackets at {where}: the eye badge says {word(badge)} and the symbol in the middle of the rune says {word(symbol)} on this capture. No touch.')
        if not sources:
            raise Refused(f'The rune inside the position brackets at {where} has no confident colour on {self._capture} (the badge colour vote is not sure and the symbol reading is '
                          f'{"too weak" if why == "weak" else "not confirmed by its second cue" if why == "pair" else "missing"}: similarity {sim:.2f}, margin {margin:.2f}); '
                          'the hue reading is not used under a bracket on a badge board. No touch. Capture again (the brackets pulse); if it repeats: HAND.')
        letter = next(iter(sources.values()))
        candidates = set()
        for x, y, label in self._flagged:
            found = re.fullmatch(r'Badge\?([A-Za-z]+(?:/[A-Za-z]+)*)', label) if (x, y) == cell else None
            if found:
                candidates |= {badge_kind.LETTER.get(n) for n in found[1].split('/')}
        if symbol and candidates and symbol not in candidates:   # (1) the reader sees a badge whose colour is one of two: the symbol must be one of them
            raise Refused(f'The rune inside the position brackets at {where}: the reader says the eye badge is {" or ".join(sorted(word(c) for c in candidates if c))} but the symbol in the middle of the rune says '
                          f'{word(symbol)} (similarity {sim:.2f}, margin {margin:.2f}). No touch.')
        if badge is None and symbol in ('d', 'h') and not symbol_runes.is_grey(frame, *cell):   # (2) a symbol-only Dark or Heart needs the rim hue cue (order 103)
            n, share = symbol_runes.rim_shares(frame, *cell)
            if n < symbol_runes.RIM_PIXELS or (symbol == 'h' and share['Dark'] > 0.10) or (symbol == 'd' and share['Dark'] < symbol_runes.RIM_SHARE):
                raise Refused(f'The rune inside the position brackets at {where}: the symbol says {word(symbol)} but the rim of the rune does not agree (the second cue of a symbol-only Dark or Heart: '
                              f'{n} rim pixels, Dark-band share {share.get("Dark", 0):.2f}). No touch.')
        hue, hue_share = marks.read_cell(frame, *cell)   # (3) the hue of marks.py cannot name the colour under a bracket, but it can say no
        if hue is not None and marks.LETTERS[hue] != letter:
            raise Refused(f'The rune inside the position brackets at {where}: the colour is read as {word(letter)} ({" and ".join(sorted(sources))}) but the hue of the rune says {hue} ({hue_share:.2f} of the pixels). No touch.')
        known = self.position_colours.setdefault(cell, set())
        known.add(letter)
        if len(known) > 1:   # work order 93: two captures read two different colours with confidence: the cell is not what any one capture says
            raise Refused(f'The rune inside the position brackets at {where} was read as {" and ".join(sorted(word(c) for c in known))} with confidence on different captures of this gate. No touch.')
        planned = self.letters.get(cell)
        if planned is not None and planned != letter:
            raise Refused(f'The plan has {planned} at {cell} but the rune inside the position brackets is {word(letter)} ({" and ".join(sorted(sources))}), read with confidence on this capture. No touch.')
        self._note(f'position bracket cell {where}: {word(letter)} read with confidence on {self._capture.partition(" (")[0]} by the {" and the ".join(sorted(sources))} '   # one line for each cell AND capture (review 107 round 2: equal readings of two captures gave one line)
                   + (f'(symbol similarity {sim:.2f}, margin {margin:.2f}) ' if symbol else '') + f'and the plan colour agrees; the bracket pulse is no source of the colour')

    def _shield_rule(self, seen):
        """Work order 74: the glass shields of the frame (state blessed, one state) are accepted only with the user's answer and a plan that
        names the decision of the wave and proves it (module docstring). Looked for on EVERY cell: the reader may call such a rune plain.
        Returns the set of the shielded cells; Refused otherwise."""
        cells = {cell for cell, kinds in seen.cells.items() if any(s.state == 'blessed' and s.confident for s in kinds)} - self.replaced   # work order 93: the replaced start cell lost its shield
        if not cells:
            return set()
        where = ' '.join(f'{x},{y}' for x, y in sorted(cells, key=lambda c: (c[1], c[0])))
        text = self.plan_text or ''
        if re.search(r'^\[TOS\] PUZZLE_MASK=', text, re.M):
            # A puzzle plan (an exact outlined shape) has its own planner and its own gates (a puzzle-outline frame is not judged cell by cell here);
            # it has no --shield-rule, so no decision can be asked of it. Open item, backlog B4 (e); the replay of the recorded puzzle turn w9plan needs this.
            self._note(f'glass shield (加護) at {where}: puzzle plan (PUZZLE_MASK), the shield decision of the wave does not apply to the puzzle planner')
            return set()
        self._kind_answer('blessed', cells, ORDINARY_HANDLING)
        found = shield_result(text)
        if found is None:
            raise Refused(f'Glass-shield runes at {where}: the plan log has no SHIELD_RESULT line, so it names no decision for them. No touch. ' + SHIELD_DECISION)
        cleared, total, first, rule, ok = found
        if rule == 'floor' or not (rule in ('clear_all', 'keep_one', 'clear_none') or re.fullmatch(r'keep:[1-9]', rule)):
            raise Refused(f'Glass-shield runes at {where}: the plan applied "{rule}", which is no decision of the wave. No touch. ' + SHIELD_DECISION)
        if not ok:
            raise Refused(f'Glass-shield runes at {where}: the plan does not meet its rule {rule} (SHIELD_RESULT ends in MISS). No touch.')
        listed = shield_cells(text)
        missing = sorted(cells - (listed or set()), key=lambda c: (c[1], c[0]))
        if missing:
            raise Refused('Glass-shield runes at ' + where + ' but the plan does not treat ' + ' '.join(f'{x},{y}' for x, y in missing)
                          + ' as shielded (no SHIELD_CELLS= entry): its rule could be broken for them. Plan again with the shielded cells marked '
                          '(turn.py and spin_one.py do it). No touch.')
        after = {}
        for m in re.finditer(r'^\[TOS\] BOARD_AFTER_ROW([0-4])=(.*)$', text, re.M):
            for x, v in enumerate(m[2].split(',')):
                after[(x, int(m[1]))] = v.strip()
        batch = first_batch(text)
        if len(after) != 30 or batch is None:
            raise Refused(f'Glass-shield runes at {where}: the plan log lacks BOARD_AFTER_ROW or FIRST_WAVE_CLEARED, so its rule {rule} cannot be checked. No touch.')
        carried = {c for c, v in after.items() if '+' in v}   # the shield travels with the rune: these are the shielded runes after the drag
        if len(carried) != total or total < len(cells):
            raise Refused(f'Glass-shield runes at {where}: the plan log shows {len(carried)} shielded cells after the drag but SHIELD_RESULT says {total} '
                          f'({len(cells)} seen on the frame). No touch.')
        in_first = len(carried & batch)
        if in_first != first:
            raise Refused(f'Glass-shield runes at {where}: SHIELD_RESULT says {first} in the first batch, FIRST_WAVE_CLEARED holds {in_first}. No touch.')
        keep = 0 if rule in ('clear_all', 'clear_none') else 1 if rule == 'keep_one' else int(rule.split(':')[1])
        broken = (rule == 'clear_all' and in_first != total) or (rule == 'clear_none' and cleared != 0) or (keep and total - cleared < keep)
        if broken:
            raise Refused(f'Glass-shield runes at {where}: rule {rule} is not met ({cleared} of {total} dissolve, {in_first} in the first batch). No touch.')
        self._note(f'glass shield (加護) at {where}: the user answered blessed (plays as its base colour); the plan applies the decision of the wave: rule {rule}, '
                   f'SHIELD_RESULT cleared {cleared} of {total} (first batch {first}) ok, shielded cells after the drag match BOARD_AFTER_ROW and FIRST_WAVE_CLEARED')
        return cells

    def _kinds(self, frame, found, flagged, done, seen=None):
        """Work order 62: explain cells by the kind of their state. Returns the set of flagged cells that a kind explains.

        Sticky and shot cells are looked for on EVERY cell (the reader may not flag them) because the route must avoid them.
        Blessed shields and thorn columns only explain cells that the reader flagged."""
        import state_kinds
        import marks
        if seen is None:
            seen = self._recognise(frame)
        labels = {(x, y): label for x, y, label in self._flagged}
        locked = getattr(found, 'locked', None) or {}   # work order 175: a locked rune is no sticky one, also where its glow has the haze (rune_light.py tells the two lights apart)
        stop = {cell: s.state for cell, kinds in seen.cells.items() for s in kinds if s.state in state_kinds.STOP_KINDS and s.confident and not (s.state == 'sticky' and cell in locked)}
        # Work order 175 (issue #169): a cell with the splash of a sticky rune is a cell that no route enters, in every phase of the splash and for every plan, also a typed one. The splash EXPLAINS nothing
        # here: a cell that the reader flags still needs what it needed before (the declared cells: _sticky).
        splash = set(marks.splashed(_small(frame))) - set(stop) - set(self.sticky)
        if splash:
            self._stop_route(dict.fromkeys(splash, 'sticky (a splash of slime over the rune)'))
        explained = set()
        if stop:
            for state in sorted(set(stop.values())):
                self._stop_answer(state, [c for c, v in stop.items() if v == state])
            self._stop_route(stop)
            for cell, state in sorted(stop.items(), key=lambda t: (t[0][1], t[0][0])):
                detail = next(s.detail for s in seen.cells[cell] if s.state == state)
                self._note(f'cell {cell[0]},{cell[1]}: {state} ({detail}); the user answered {state} (do not touch); the plan route avoids it')
                # A flagged cell is explained as sticky only if the reader called it a glow candidate (`^`); any other flag stays unknown.
                if cell in flagged and (state == 'shot' or '^' in labels.get(cell, '')):
                    explained.add(cell)
        columns = sealed_columns(self.plan_text)
        for cell in sorted(flagged, key=lambda c: (c[1], c[0])):
            if cell in explained or cell in done:
                continue
            label = labels.get(cell, '')
            flags = ''.join(ch for ch in label if not ch.isalpha())
            kinds = {s.state: s for s in seen.cells.get(cell, [])}
            if not flags or any(ch not in '*+^' for ch in flags):
                continue                         # a flag that no kind explains: the cell stays unknown
            if ('+' in flags or '^' in flags) and 'blessed' not in kinds:
                continue                         # a shield or glow that is no known kind
            if '*' in flags:
                if columns is None or cell[0] not in columns:
                    continue                     # the plan does not know the thorn column: the cell stays unknown
                self._kind_answer('thorn', [cell], None)
                self._note(f'cell {cell[0]},{cell[1]}: thorn ({label}); the user answered thorn; the plan seals column {cell[0]} (SEALED_COLS)')
            if 'blessed' in kinds:
                self._kind_answer('blessed', [cell], ORDINARY_HANDLING)   # work order 74: one state (an old answer shield counts, known_states.py)
                self._blessed_colour(frame, cell, kinds['blessed'])
            explained.add(cell)
        return explained

    def _blessed_colour(self, frame, cell, seen):
        """A blessed rune plays as its base colour: the colour under the shield must be readable and agree with the plan."""
        import marks
        colour = marks.base_colour(frame, *cell, glow=True)
        if colour is None:
            if self._off_plan(cell):
                self._note(f'cell {cell[0]},{cell[1]}: blessed ({seen.detail}); its colour is not readable but the cell is off the route and out of the first-batch clear; accepted')
                return
            raise Refused(f'The colour under the shield at {cell} is not readable and the plan does not show that the cell is off the route '
                          f'and out of the first-batch clear (FIRST_WAVE_CLEARED). No touch.')
        planned = self.letters.get(cell)
        if planned is not None and planned != marks.LETTERS[colour]:
            raise Refused(f'The plan has {planned} at {cell} but the rune under the shield is {colour}. No touch.')
        self._note(f'cell {cell[0]},{cell[1]}: blessed ({seen.detail}); a glass shield (加護), plays as {colour}; the user answered blessed (plays as its base colour)')
        if not self.letters:
            self._note(f'cell {cell[0]},{cell[1]}: plan letter not checked (the plan has no BOARD_ROW lines)')

    def _off_plan(self, cell):
        """True when the plan proves that CELL is not on the route and not in the first-batch clear (work order 62)."""
        batch = first_batch(self.plan_text)
        return self.route is not None and batch is not None and cell not in self.route and cell not in batch

    def _resolve_unsure_badges(self, frame, found, badges, unsure):
        """Work order 96 (item 3, issue #65): a badge cell that the colour vote cannot decide (`Badge?Heart/Fire`, `Badge?Heart/Light`) is decided by its SYMBOL when the picture of the rune body
        names one of the two candidates (symbol_runes: a heart is a Heart whatever the glow does to its hue). Arena 2026-12-17, team 1-28, butterfly badges: b1 W1 2,1 (a Heart: its red glow at the
        bottom edge made 6 spike runs, `END mark`, and split the vote Heart/Fire) and b1 W5 5,0 under the gold border of a shape outline (best colour Heart 0.70 of the votes, need 0.7).
        A cell is decided when ALL hold: the reader's only label on it is `Badge?A/B`; the reason is a colour vote (`best colour ...`, `second colour ...`) or the END spikes on a board with no GO
        tag and no spark sliver pointing at the cell (the glow of a Heart, not the END mark); the symbol reading is confident (similarity 0.6, margin 0.25) and is one of the two candidates.
        A symbol that names another colour, a reading that is not confident and every other reason (a glow, a skull, a GO or END mark that is really there) keep the cell unsure. Returns
        {cell: letter} (the cell is then an accepted badge colour, the plan's letter must equal it).
        The behaviour rule for a cell that stays unsure (symbol not confident): the typed letter of the plan stands ONLY when it is one of the two candidates AND the plan proves that the cell
        is not on the route and not in the first-batch clear (`_off_plan`), AND the symbol, if it reads, does not name another colour. The first batch is what the shields and the damage of
        the wave depend on; a cell that is not part of it cannot change that. (Both arena cells of 2026-12-17 were in the first batch: the symbol decides them, not this rule. Replay-proven only.)"""
        import symbol_runes
        sys.path.insert(0, str(PHONE/'tools'))
        import badge_kind
        import marks
        out = {}
        labels = {}
        for x, y, label in self._flagged:
            labels.setdefault((x, y), []).append(label)
        for cell, (names, why) in sorted({**unsure, **badges.refused}.items(), key=lambda t: (t[0][1], t[0][0])):
            if labels.get(cell) != [f'Badge?{names}'] or cell in self.replaced or cell in set(found.position) or cell in self.position_cells:
                continue   # a cell inside position brackets keeps its own rule (work order 93; work order 107: `_bracket_colour` reads it by the badge colour or the symbol, with this rule of the candidates inside it)
            by_vote = re.match(r'(best|second) colour ', why) is not None
            by_spikes = 'END mark' in why and found.go is None and int(marks.spark_scores(frame)[cell[1]][cell[0]]) < marks.SPARK_MIN
            if not (by_vote or by_spikes) and self._end_spill_neighbour(frame, found, cell, why):
                # Work order 108 (issues #9, #10): the cell NEXT TO the END cell on a board whose GO tag and END mark were both found. The red sparks of END spill over its border, the reader counts
                # them as its own spikes and splits the vote (`Badge?Heart/Fire`, reason END mark): arena 2026-12-14 c2w3 4,0 and c5w2 4,4, an enhanced Heart each; the gate refused the reference
                # or, as the sparks came and went, the badge cells changed between the two captures. Decided by symbol_runes.glow_cell with TWO sources (round 2 of review 108, said exactly: `both` = the checked OR the plain
                # symbol AND a hue vote that agree and do not conflict; `symbol` = the checked symbol with the symmetry and rim cues; `hue` alone and `silhouette` never), which must be one of the two candidates.
                name, how = symbol_runes.glow_cell(frame, *cell)
                candidates = {badge_kind.LETTER.get(n) for n in names.split('/')}
                if name is not None and how in ('both', 'symbol') and symbol_runes.NAME_LETTER[name] in candidates:
                    out[cell] = symbol_runes.NAME_LETTER[name]
                    self._note(f'cell {cell[0]},{cell[1]}: eye badge next to the END mark, the red sparks split the colour vote {names} ({why}); the symbol of the rune is {name} (glow_cell: {how}; `both` = symbol and hue vote agree, `symbol` = checked symbol with its rim cue), '
                               f'one of the two candidates: it plays as {name}')
                continue
            if not (by_vote or by_spikes):
                continue
            candidates = [n for n in names.split('/')]
            letters = {badge_kind.LETTER.get(n) for n in candidates}
            symbol, sim, margin = symbol_runes.read_symbol(frame, *cell)
            if symbol is not None and symbol_runes.NAME_LETTER[symbol] in letters:
                out[cell] = symbol_runes.NAME_LETTER[symbol]
                self._note(f'cell {cell[0]},{cell[1]}: eye badge, the colour vote could not decide {names} ({why}); the symbol in the middle of the rune is {symbol} '
                           f'(similarity {sim:.2f}, margin {margin:.2f}), one of the two candidates: it plays as {symbol}')
                continue
            planned = self.letters.get(cell)
            if symbol is None and planned in letters and self._off_plan(cell):
                out[cell] = planned
                self._note(f'cell {cell[0]},{cell[1]}: eye badge, {names} not decided by the vote or the symbol; the typed letter {planned} is one of the two candidates and the plan proves that the cell '
                           f'is not on the route and not in the first-batch clear: it stands')
        return out

    def _end_spill_neighbour(self, frame, found, cell, why):
        """Work order 108: True when CELL touches the END cell (the 8 cells around it), the board shows both a GO tag and an END mark, the reader's reason is the END spikes, and no spark sliver
        points at CELL itself (a sliver that points at it would be an END mark of its own: two END marks are refused elsewhere). The sparks come and go, so the test is geometry, not the cells that
        the sparks of this capture happen to hold."""
        import marks
        go, end = getattr(found, 'go', None), getattr(found, 'end', None)
        if 'END mark' not in why or go is None or end is None or cell in (tuple(go), tuple(end)):
            return False
        ex, ey = end
        if max(abs(cell[0] - ex), abs(cell[1] - ey)) != 1:
            return False
        return int(marks.spark_scores(frame)[cell[1]][cell[0]]) < marks.SPARK_MIN

    def _shock_hand(self, frame, kind, silhouette=None):
        """Work order 103 round 2 (review 103, Medium): the symbol does not protect a SHOCKED rune on a black-and-white or dragon board (the plain symbol names a shocked Dark on few frames, and one
        time in three as Heart: symbol_tables.py table 6) and the reader gives it the SAME label `Name^` as the dragon glow. So the board is HAND (Refused, with this reason) when (a) the plan names shocked cells (电擊, `--shocked`), or (b) the lightning test
        of marks (halo_cells: bright blue arcs in the corner zone; none on a recorded dragon or black-and-white board, 31 and 20 frames) sees a cell, or (c) the white-with-blue test (find_shocked)
        sees a cell that is not a pale Water gem read by its SILHOUETTE (the white wash of the glow trips that test on exactly those cells; None: a black-and-white board, which has no such gem). The enemy
        skill 電擊 on such a board means HAND. The words of (b) and (c) are the ones of symbol_runes.shock_refusal."""
        import symbol_runes
        if self.shocked:
            raise Refused(f'{kind}: the plan names shocked cells ({" ".join(f"{x},{y}" for x, y in self.shocked)}; 電擊): a shocked rune on a {kind.lower()} cannot be read by its symbol (the lightning washes it out). HAND: the commander reads the board. No touch.')
        why = symbol_runes.shock_refusal(frame, silhouette)
        if why:
            raise Refused(f'{kind}: {why}. No touch.')

    def _symbol_boards(self, frame, flagged):
        """Work order 96 (item 4, issue #65), order 103 (rounds 1 and 2). Two boards that the colour reader cannot read, read by their SYMBOLS (symbol_runes.py, the CHECKED reading: similarity 0.70, margin 0.40,
        a second cue for Dark and Heart):
        (a) a BLACK-AND-WHITE board (幽閉空間: the reader calls every cell Hurricane): accepted only when EVERY one of the 30 cells is read by its symbol with confidence AND the plan carries a typed board
        (BOARD_ROW) whose 30 letters equal the symbols. A letter that differs from a confident symbol is refused and named (the typed board is checked cell by cell). A cell that does not read keeps the old
        refusal for the whole board. Only the label `Hurricane` is explained; `Name!` only when EVERY flagged cell has it and every cell carries the dragon badge (the glowing board of 12-17: 30 of 30);
        `Name^` (the reader's electric flag), a lone `!` and every other label stay for the gate.
        (b) a DRAGON-glow board (every cell has the dragon emblem): a flagged cell whose colour is accepted (glow_cell) needs no user answer. A typed letter that differs from ANY reading of a cell (accepted
        or only plain) is refused and named (2026-12-17: a Dark typed as Heart at 5,1 went into a move). A cell that NOTHING reads (a pale Water gem in the glow phases with too little rim, a washed Dark) and
        that the reader did not flag is REFUSED and named, typed letter or not (review 103, High: on most captures the node reader flags nothing and stops on the outline instead); a flagged one stays a
        question as before. A pale Water read by its silhouette is explained only when the typed board has Water there.
        (c) on both kinds a board with a cell that may be shocked is HAND (_shock_hand).
        Returns the flagged cells that are explained."""
        import marks
        import symbol_runes
        known = set()
        flagged_cells = set(flagged)
        labels = {}
        for x, y, label in self._flagged:
            labels.setdefault((x, y), []).append(label)
        mono = symbol_runes.monochrome_board(frame)
        if mono is not None:
            self._shock_hand(frame, 'Black-and-white board')
            unread = sorted(c for c, (name, _, _) in mono.items() if name is None)
            if unread or not self.letters:
                return known   # not every cell reads, or no typed board to check: the old refusal (named cells, Hurricane) stands
            wrong = sorted(c for c, (name, _, _) in mono.items() if self.letters.get(c) != symbol_runes.NAME_LETTER[name])
            if wrong:
                raise Refused('Black-and-white board: the typed board disagrees with the symbols at ' + '; '.join(
                    f'{x},{y} (typed {self.letters.get((x, y))}, symbol {mono[x, y][0]} {mono[x, y][1]:.2f})' for x, y in wrong) + '. Read the cells from a full-size capture and type them again. No touch.')
            # round 2: `Hurricane` is what black and white makes. `Name!` is explained only when the whole board has it AND the dragon badge (the glowing board of 12-17: 30 of 30 cells); a `!` on some cells
            # is the reader's no-pickup flag (briar) and `Name^` is its electric flag: they stay for the gate.
            every_bang = bool(flagged_cells) and all(re.fullmatch(r'[A-Za-z]+!', l) for c in flagged_cells for l in labels.get(c, [])) and len(flagged_cells) == 30 and symbol_runes.has_dragon_board(frame)
            ok = lambda c: all(l == 'Hurricane' or (every_bang and re.fullmatch(r'[A-Za-z]+!', l)) for l in labels.get(c, ['Hurricane']))
            known |= {c for c in flagged_cells if ok(c)}
            self._note('black-and-white board (幽閉空間): all 30 cells read by their symbols (lowest similarity '
                       f'{min(v[1] for v in mono.values()):.2f}, lowest margin {min(v[2] for v in mono.values()):.2f}) and the typed board agrees on every cell; the reader labels ({len(known)} of {len(flagged_cells)} cells) are not used'
                       + ('' if len(known) == len(flagged_cells) else '; the cells with the label of another mark stay for the gate: ' + ' '.join(f'{x},{y}' for x, y in sorted(flagged_cells - known, key=lambda c: (c[1], c[0])))))
            return known
        glow, evidence_all = symbol_runes.dragon_readings(frame)
        if glow is None:
            return known
        silhouette = {c for c, (name, how) in glow.items() if how == 'silhouette'}
        self._shock_hand(frame, 'Dragon-enhanced board', silhouette)
        confident = {c: name for c, (name, how) in glow.items() if name}
        evidence = {c: (name, how) for c, (name, how) in evidence_all.items() if name}   # work order 103: a typed letter is checked against ANY reading of the cell (the stricter direction), a cell is explained only by an accepted one
        wrong = sorted(c for c, (name, how) in evidence.items() if self.letters.get(c) is not None and self.letters[c] != symbol_runes.NAME_LETTER[name])
        if wrong:
            raise Refused('Dragon-enhanced board: the typed board disagrees with the reading at ' + '; '.join(
                f'{x},{y} (typed {self.letters[x, y]}, read {evidence[x, y][0]} by {evidence[x, y][1]})' for x, y in wrong) + '. Read the cells from a full-size capture and type them again. No touch.')
        # work order 103: a pale Water gem (silhouette and blue rim, one board of evidence) is explained only when the typed board has Water there
        pale_without_letter = {c for c in silhouette if self.letters.get(c) != symbol_runes.NAME_LETTER[confident[c]]}
        # round 2 (review 103, High): a cell that nothing reads, and a pale Water without its typed letter, is a question. When the reader flagged it the old question stands; when it did not (the
        # reader stops on the outline and flags nothing on most captures) it must still stop the move here: a typed letter alone never names a rune that no reading names.
        unasked = sorted(({c for c, (name, how) in glow.items() if name is None} | pale_without_letter) - flagged_cells, key=lambda c: (c[1], c[0]))
        if unasked:
            raise Refused('Dragon-enhanced board: no reading for ' + ' '.join(f'{x},{y}' for x, y in unasked) + ' (' + '; '.join(
                f'{x},{y} {glow[x, y][1]}' + (f', typed {self.letters[x, y]}' if self.letters.get((x, y)) else ', no typed letter') for x, y in unasked)
                          + '): a cell that nothing reads is a question, flagged by the reader or not, and a typed letter alone does not answer it. Capture again in another glow phase (1 to 2 s later): no answer opens a cell that the reader did not flag. No touch.')
        explained = {c for c in flagged_cells if c in confident and c not in pale_without_letter and all(re.fullmatch(r'[A-Za-z]+\^', l) for l in labels[c])}
        if explained:
            known |= explained
            self._note(f'dragon-enhanced board: {len(explained)} flagged cell(s) are the glow of the dragon badge, read by their symbol or hue ({len(confident)} of 30 cells read): '
                       + ' '.join(f'{x},{y}' for x, y in sorted(explained, key=lambda c: (c[1], c[0]))) + '; no user answer needed' + ('; the typed board agrees on every cell that reads' if self.letters else '; the plan has no typed board to compare'))
        return known

    def _end_cell_agrees(self, frame, cell, trust):
        """Work order 96 (item 2), review 96 round 1: the END cell. The colour under the sparks is the hue VOTE of the frame with the sparks painted out, else the SYMBOL of the rune, else the old
        median hue (marks.end_colour; a vote and a symbol that differ are no answer and refuse). The typed letter alone never names the colour. A cell that reads nothing keeps the old rules
        (a badge board: the plan colour stands: `_colour_agrees`)."""
        import marks
        name, how = marks.end_colour(frame, cell, self.letters, skull=cell in marks.analyse(frame).skulls)
        if name is None and how.startswith('conflict'):
            raise Refused(f'The colour under the END mark at {cell} is not sure ({how}). No touch.')
        if name is None:
            if trust and self._badge_says(frame, cell):
                # Work order 89 (item 6): the END sparks hide the colour, nothing reads it, and the badge reading agrees with the plan colour (an accepted badge colour equal to it, or candidates
                # that include it). Work order 108: this used to run BEFORE the vote and the symbol and skipped them (free stage b_goend28, END on an enhanced Heart: a typed Fire passed because
                # the badge candidates were Heart/Fire); now it runs only when no vote and no symbol read the cell, and the ring of the gem must support the plan colour too.
                self._ring_agrees(frame, cell, 'END sparks')
                return
            try:
                self._colour_agrees(frame, cell, tag=False, plan_trust=trust)   # the old rules (a badge board: the plan colour stands; a cell off the plan)
                return
            except Refused as error:
                if 'not readable' not in str(error):
                    raise
                raise Refused(f'{error} (read again with the END sparks painted out: {how})') from error
        planned = self.letters.get(cell)
        if planned is not None and planned != marks.LETTERS[name]:
            raise Refused(f'The plan has {planned} at {cell} but the rune under the mark is {name} ({how}). No touch.')
        if how == 'symbol':
            self._note(f'cell {cell[0]},{cell[1]}: END mark, the colour under the sparks is {name}, read by the symbol of the rune (no hue vote is possible on this rune)')

    def _end_neighbours(self, frame, end, cells):
        """Work order 96 (item 2): the cells that the END sparks spill on and that the reader flags with a lone `$` are known when `end_spill_explained` says so (see there); a plan letter
        that differs from the colour read is refused. Returns the cells explained."""
        import marks
        explained = end_spill_explained(frame, end, cells, position_cells=self.position_cells)
        for cell, (colour, share) in explained.items():
            planned = self.letters.get(cell)
            if planned is not None and planned != marks.LETTERS[colour]:
                raise Refused(f'The plan has {planned} at {cell} but the rune next to the END mark is {colour} (read with the sparks painted out). No touch.')
            label = next(l for x, y, l in cells if (x, y) == cell)
            self._note(f'cell {cell[0]},{cell[1]}: the flag {label} is the END sparks spilling over from {end[0]},{end[1]}; read with the sparks painted out it is {colour} '
                       f'(vote {share:.2f}) and the plan has {planned or "no letter"}')
        return set(explained)

    def _ring_agrees(self, frame, cell, what):
        """Work order 108: the plan letter of a cell under a GO tag or END sparks that no hue vote and no symbol reads may stand (the rule of work order 89, a badge board) only when the RING of
        the gem supports that colour (marks.ring_supports: the rim colour that the plate and the sparks leave; it can only agree or refuse). Returns the text for the note line."""
        import marks
        letter = self.letters.get(cell)
        names = {v: k for k, v in marks.LETTERS.items()}
        if letter is None:
            raise Refused(f'The colour under the {what} at {cell} is not readable and the plan has no letter for it. No touch.')
        ok, why = marks.ring_supports(frame, cell[0], cell[1], names[letter])
        if not ok:
            raise Refused(f'The colour under the {what} at {cell} is not readable by hue or symbol, and the plan letter {letter} is not supported by the ring of the rune ({why}). No touch. '
                          'HAND: the commander reads the cell from a full-size capture series.')
        return why

    def _badge_says(self, frame, cell):
        """Work order 89: True when the badge reader's reading of CELL agrees with the plan's letter: an accepted badge colour equal to it, or a refused or unsure reading
        whose candidates include it. Refused (Refused) when an accepted badge colour differs. False when the reader says nothing about the cell or the plan has no letter."""
        sys.path.insert(0, str(PHONE/'tools'))
        import badge_kind
        planned = self.letters.get(cell)
        if planned is None:
            return False
        badges = self.badger(frame)
        if cell in badges.accepted:
            if badges.accepted[cell] != planned:
                raise Refused(f'The plan has {planned} at {cell} but the rune under the eye badge is {badge_kind.WORD[badges.accepted[cell]]}. No touch.')
            return True
        reading = {**(getattr(badges, 'unsure', None) or {}), **badges.refused}.get(cell)
        if reading is None:
            return False
        return planned in {badge_kind.LETTER.get(n) for n in reading[0].split('/')}

    def _badge_board(self, frame):
        """True when the frame is a badge board: the badge reader accepted at least BADGE_BOARD_MIN cells (work order 89)."""
        return len(self.badger(frame).accepted) >= BADGE_BOARD_MIN

    def _colour_agrees(self, frame, cell, tag=False, skull=False, glow=False, iced=False, plan_trust=False):
        import marks
        seen = marks.base_colour(frame, *cell, skull=skull or cell in marks.analyse(frame).skulls, tag=tag, glow=glow, iced=iced)
        if seen is None and tag:
            seen = marks.read_cell(frame, *cell)[0]   # work order 96: the GO tag hides part of the rune; the hue vote (85 percent) of the rest still names the colour (m400: Water 0.94)
        if seen is not None and tag and not (skull or cell in marks.analyse(frame).skulls):
            # Review 110 round 2 (Low): the rule of marks.go_colour. The green burst round the tag can give a median hue (Wood, Light) that the rune does not have; a typed plan with that letter
            # passed. The colour must also be the one of the ring of the gem. (Not with a Pandora skull: its purple is in the ring.)
            ok, why = marks.ring_supports(frame, *cell, seen)
            if not ok:
                raise Refused(f'The colour under the GO tag at {cell} is not sure: the hue says {seen}, but {why}. No touch. HAND: the commander reads the cell from a full-size capture series.')
        if seen is None and plan_trust and self.letters.get(cell) is not None:
            # Work order 89 (item 6): the GO tag (or the END sparks) hides the colour of a badge rune, and the reader cannot give it. On a badge board whose other cells the reader
            # accepted, and with GO, END and the route checked above, the plan's colour for this cell stands. The commander's rows (b/m37.ref.png: all Water, GO 4,3, END 4,0)
            # were typed after the same look at the picture. Said in one note line.
            support = self._ring_agrees(frame, cell, 'GO tag' if tag else 'END sparks')   # work order 108: the plan colour stands only where the ring of the gem supports it too
            line = (f'cell {cell[0]},{cell[1]}: the colour under the {"GO tag" if tag else "END sparks"} is not readable by hue or symbol on this badge board; the plan colour {self.letters[cell]} stands '
                    f'(GO, END and the route are checked; {support})')
            if line not in self.notes:
                self.notes.append(line)
            return
        if seen is None:
            # Work order 62: a skull under a thorn hides its colour. That matters only if the cell is played: on the route or
            # cleared by the first batch. A GO or END tag is always on the route.
            if not tag and self._off_plan(cell):
                line = (f'colour under the mark at {cell} is not readable; the cell is not on the route and not in the first-batch '
                        f'clear (FIRST_WAVE_CLEARED), so it is accepted')
                if line not in self.notes:
                    self.notes.append(line)
                return
            raise Refused(f'The colour under the mark at {cell} is not readable. No touch.' if tag or self.route is None
                          else f'The colour under the mark at {cell} is not readable and the plan does not show that the cell is '
                               f'off the route and out of the first-batch clear (FIRST_WAVE_CLEARED). No touch.')
        planned = self.letters.get(cell)
        if planned is not None and planned != marks.LETTERS[seen]:
            raise Refused(f'The plan has {planned} at {cell} but the rune under the mark is {seen}. No touch.')

    def _refuse_blocked(self, cells):
        """Work order 116: raise Refused when CELLS {(x, y): kind of BLOCK_REASONS} is not empty. Nothing opens such a board, except the exception rule for the 淨化印記 mark
        (allow_marks), and only when the cells it names are EXACTLY the marked cells of this reading."""
        for kind in ('dark', 'fogged', 'unclear_fog', 'purify_mark'):
            where = sorted((c for c, k in cells.items() if k == kind), key=lambda c: (c[1], c[0]))
            if kind == 'purify_mark' and self.allow_marks:
                if set(where) != self.allow_marks:
                    text = lambda group: ' '.join(f'{x},{y}' for x, y in sorted(group, key=lambda c: (c[1], c[0]))) or 'none'   # noqa: E731
                    raise Refused(f'--allow-kind purify_mark names {text(self.allow_marks)} but the reader marks {text(where)} on {self._capture} (marked and not named: {text(set(where) - self.allow_marks)}; '
                                  f'named and not marked: {text(self.allow_marks - set(where))}). The list must be exactly the marked cells. No touch.')
                continue
            if where:
                named = 'the board' if kind == 'dark' else ' '.join(f'{x},{y}' for x, y in where)
                raise Refused(f'Rune state {kind} at {named}: {BLOCK_REASONS[kind]}. No touch.' + ('' if kind == 'dark' else ' HAND: the commander looks at the frame.'))

    def _exception_cells(self, frame):
        """Work order 116 round 2: the marked cells of drag.py --allow-kind purify_mark (both readers already marked exactly these). They need no per-pixel answer. The mark hides the other flags of
        the node reader on the cell, so its label WITHOUT the mark must be a plain colour, and that colour, the hue of the rune (marks.base_colour) and the plan letter must be the same. Work order 127: a no-entry sign over the marked rune is refused BY RULE (marks.sign_over: the sign dims the rune;
        gods-night/b c44-after.png, the three cells 3,0 4,0 2,2), no longer by the chance that the reader misreads one of them (Fire for Light). Returns the cells."""
        if not self.allow_marks:
            return set()
        under = self.under(frame)
        letters = {'Water': 'w', 'Fire': 'f', 'Wood': 'g', 'Light': 'l', 'Dark': 'd', 'Heart': 'h'}
        for cell in sorted(self.allow_marks, key=lambda c: (c[1], c[0])):
            where, label, planned = f'{cell[0]},{cell[1]}', under.get(cell), self.letters.get(cell)
            if planned is None:
                raise Refused(f'The marked rune at {where}: the plan has no board (BOARD_ROW lines), so its colour cannot be checked. No touch.')
            if label not in letters:
                raise Refused(f'The marked rune at {where} carries another mark (the reader calls it {label or "nothing"} without the 淨化印記 mark): --allow-kind purify_mark does not cover it. No touch. '
                              'HAND: the commander looks at the frame.')
            if letters[label] != planned:
                raise Refused(f'The plan has {planned} at {cell} but the reader calls the marked rune {label}. No touch. HAND: the commander looks at the frame.')
            import marks
            sign = marks.sign_over(_small(frame), *cell)   # work order 127: a no-entry sign over a marked rune dims it; refused by rule (gods-night/b c44-after.png), not by the chance of a misread colour
            if sign:
                raise Refused(f'The marked rune at {where} is not a clean rune: {sign}. --allow-kind purify_mark does not cover a rune with a second mark. No touch. HAND: the commander looks at the frame.')
            self._colour_agrees(frame, cell)
        self._note('exception rule for marks (purify_mark) at ' + ' '.join(f'{x},{y}' for x, y in sorted(self.allow_marks, key=lambda c: (c[1], c[0])))
                   + ': no per-pixel user answer asked for these cells; the plan letter, the reader and the hue agree on each; every other check applies')
        return set(self.allow_marks)

    def _board_state(self, frame):
        """Work order 89 (item 7): a board state that the gate NAMES and refuses (the hand-off is one line). Nothing here opens a move."""
        import marks
        import state_kinds
        self._refuse_blocked(state_kinds.blocked_cells(frame))   # work order 116: fog and the 淨化印記 mark
        if marks.find_bloodbath(frame):
            shares = marks.bloodbath_shares(frame)
            raise Refused(f'Board state 血浴地型 (bloodbath overlay): a dim red tint on {sum(s >= marks.BLOODBATH_CELL for s in shares)} of 30 cells hides the rune colours and the reader '
                          'gives wrong ones under it (諸神 W7 m41: Wood and Water! on an all-Water board). No touch. HAND: the commander checks the frame, names the colours and sends the move '
                          'with the exception rule; the enemy skill sets the team attack to 0 only when the move ENDS on an overlay cell, a launch (攻略) ignores enemy skills.')

    def _buoy(self, frame):
        """Work order 93: the move starts on the portrait of slot N only when THIS frame shows the 起動浮標 on THAT portrait and the dimmed board of a buoy move.
        Review 93 round 1 (L): a buoy board WITHOUT --start-portrait is refused by name (a drag from a board cell is not valid in that turn)."""
        import cv2
        import marks
        small = cv2.resize(frame, (540, 1170), interpolation=cv2.INTER_AREA) if frame.shape[:2] == (2340, 1080) else frame
        if not self.start_portrait:
            if marks.find_buoy(small) is not None and marks.buoy_dimmed(small):
                raise Refused(f'The buoy mark (起動浮標) is on the portrait of slot {marks.find_buoy(small)} and the board is the dimmed board of a buoy move: the move must start on that portrait '
                              '(drag.py --start-portrait N, plan made with --touch-route --start-portrait N --portrait-colour L). No touch.')
            return
        slot = marks.find_buoy(small)
        if slot != self.start_portrait:
            raise Refused(f'The move starts on the portrait of slot {self.start_portrait}, but the buoy mark (起動浮標) is '
                          + ('not seen on any portrait' if slot is None else f'on the portrait of slot {slot}') + ' on this frame. No touch.')
        if not marks.buoy_dimmed(small):
            raise Refused('The board is not the dimmed board of a buoy move (every rune tinted dark until the first touch): another screen or a move that is already running. No touch.')

    def _planned_grid(self):
        """Work order 164: True for a move that spin_one.py planned on a board with the green grid (grid_board.PLANNED); a typed `--overlay grid` is the plain name and is not this."""
        import grid_board
        return isinstance(self.overlay, grid_board.Planned)

    def _without_grid(self, frame):
        """Work order 164: FRAME as it is, or for a planned grid board the picture with the grid taken out (every rule judges that one). A picture without the grid, or one that the grid does not explain,
        is Refused: the plan is not for this board."""
        if not self._planned_grid():
            return frame
        import grid_board
        import marks
        try:
            found = grid_board.look(frame)
        except grid_board.Unexplained as error:
            raise Refused(f'The plan is for a board under the green grid ({grid_board.TEXT}), but on {self._capture}: {error}. No touch.') from error
        self._over_grid = set(marks.analyse(frame).skulls)
        self._note(f'green grid ({grid_board.TEXT}) taken out of {self._capture} (phase {found.phase:.2f}, it explains {found.share:.0%} of the wood between the runes): every cell is judged on the picture without it')
        return found.frame

    def preflight(self):
        self._capture = 'the reference capture (take a NEW reference, then send again)'
        self.reference = self._without_grid(self._read_reference())   # work order 164: also for drag.py: on a picture without the grid `overlay_ignored` leaves no cell out, so its comparison covers all 30
        self._buoy(self.reference)
        self._board_state(self.reference)
        cells = self.known_marks(self.reference, self.inspector(self.reference) or [])   # always: sticky and shot cells matter on a frame that the reader accepts too
        if cells:
            self._require(upscale(self.reference), cells)

    def veto(self, live):
        """Inside the capture-age window: one reader run; a heavy answer lookup only if the live frame differs."""
        self._capture = 'the capture before the touch (send again)'
        live = self._without_grid(live)
        self._buoy(live)
        self._board_state(live)
        self._owner_pixels(live)   # work order 160
        cells = self.known_marks(live, self.inspector(live) or [])
        if not cells:
            return
        full = upscale(live)
        fresh = [c for c in cells if crop_png(full, c[0], c[1]) not in self.covered]
        if fresh:
            self._require(full, fresh)


def owner_look(frame, review=None):
    """Work order 160, for spin_one.py before the search: the set cells (OWNER_CELLS) judged on the planning capture as PreTouch judges them before the touch. Returns {cell: owner_cells.Look}; raises
    Refused. {} when the node reader stops on the board by itself (fog, 淨化印記, a dark board, the outline of a shape): the solver then stops with the text that it has without a set cell."""
    import marks
    import owner_cells
    pre = PreTouch(None, review=review, sticky={})
    owner_cells.CRACKED = owner_cells.cracked(_small(frame), pre.owner) if pre.owner else frozenset()   # issue #177: no route enters a weathered rune that he set
    if not pre.owner:
        return {}
    cells = inspect(frame) or []
    if _ABORTS.get(_frame_key(frame)) or any(label in BLOCK_LABELS for _, _, label in cells):
        return {}
    pre._owner(frame, cells, marks.analyse(frame), pre._recognise(frame), planned=False)
    return pre.owner_looks


def marks_of(frame, review=None):
    """Work order 160, for the service of the app (its field `reading`): {cell: owner_cells.Look} of all 30 cells of FRAME, with the names that a stop `owner_cell_mark` uses. {} when the node reader stops on the
    whole board. It opens nothing."""
    import marks
    pre = PreTouch(None, review=review, sticky={})
    cells = inspect(frame) or []
    if _ABORTS.get(_frame_key(frame)) or any(label in BLOCK_LABELS for _, _, label in cells):
        return {}
    return pre._looks(frame, [(x, y) for y in range(5) for x in range(6)], cells, marks.analyse(frame), pre._recognise(frame), [c for c, label in plain_labels(frame).items() if label == 'Light'])


def frozen_seen(seen):
    """The cells that the recogniser sees as frozen (full ice crystal, confident); SEEN is a state_kinds.Recognised."""
    return {cell for cell, kinds in seen.cells.items() if any(s.state == 'frozen' and s.confident for s in kinds)}


def frozen_gate(frame, route, plan_text, review=None):
    """Work order 73, for callers that do not run PreTouch (the fast loop of turn.py): the frozen cells of FRAME are accepted only with the
    user's answer and a plan that never dissolves them (module docstring). Returns the log lines (one per frozen cell); raises Refused."""
    pre = PreTouch(None, review=review, route=route, plan_text=plan_text)
    pre._frozen(pre._recognise(frame), set())
    return pre.notes


def shield_gate(frame, route, plan_text, review=None):
    """Work order 74, for callers that do not run PreTouch (the fast loop of turn.py): the glass shields of FRAME are accepted only with the user's
    answer and a plan that names the decision and proves it (module docstring). Returns the log lines; raises Refused."""
    pre = PreTouch(None, review=review, route=route, plan_text=plan_text)
    pre._shield_rule(pre._recognise(frame))
    return pre.notes


def locked_refusal(count):
    """The text of the stop for a plan that clears COUNT locked runes (work order 127, owner decision of 2026-12-22)."""
    return (f'The plan clears {count} locked rune(s) (each one costs 20 percent of the team attack). Owner decision of 2026-12-22: a plan never clears a locked rune (limit {LOCKED_CLEAR_LIMIT}) '
            'until a live wave shows the real cost. HAND: a board that cannot be played without clearing one is a hand-off.')


def noentry_answered(colour, review=None, serial=None, rules=None):
    """(True, '') when the user answered the state no_solvable for COLOUR (a colour name) with the handling MOVABLE_HANDLING, else (False, reason). Work order 127 (issue #6): a rune under the
    no-entry sign goes to the solver ONLY as far as the stored answer says: its colour (the answer of 2026-12-13 names Water) and "may be moved, does not dissolve"."""
    rules = rules or PreTouch(None, review=review, serial=serial)._rules()
    rule = rules.lookup(colour.lower(), 'no_solvable')
    if rule.handling == MOVABLE_HANDLING:
        return True, ''
    if rule.handling:
        return False, f'the user answered the handling "{rule.handling}" for a {colour} rune under the sign, this check only knows "{MOVABLE_HANDLING}"'
    known = sorted({k[0] for k in rules.by_state if k[1] == ('no_solvable',)})
    return False, (f'{rule.reason or "no user answer"} (state no_solvable, colour {colour.lower()}); the stored answers for the sign cover: {", ".join(known) or "no colour"}')


def sticky_worded(review=None):
    """The pixel hashes (sha256 of the 180x180 crop) of the stored user answers whose state is FREE TEXT that names sticky (not the state name `sticky` itself: "sticky.", "same as sticky",
    "sticky. when drag touched, it will stop"). Work order 127 (owner decision 5 of 2026-12-22): the tools treat such a cell as sticky, do not touch; the answers stay as they are. Read from the
    review sheet and from the tracked catalogue; an unreadable store gives an empty set (these answers open nothing anyway)."""
    sys.path.insert(0, str(PHONE/'tools'))
    out = set()
    try:
        import known_states
        from labelled import catalogue
        from review_queue import sheet
        review = Path(review or known_states.REVIEW)
        named = lambda state: 'sticky' in (state or '').lower() and (state or '').strip().lower() != 'sticky'   # noqa: E731
        for key, row in sheet(review).items():
            if row.get('who') == 'user' and named(row.get('state')):
                crop = review / 'items' / key / 'crop.png'
                if crop.is_file():
                    out.add(known_states.crop_hash(crop.read_bytes()))
        for row in catalogue(review.parent / 'labelled').values():
            if named(row.get('state')) and row.get('pixel_hash'):
                out.add(row['pixel_hash'])
    except (OSError, ValueError, KeyError, TypeError, ImportError):
        return out
    return out


def sticky_gate(frame, route, plan_text, cells, review=None, capture='this capture'):
    """Work order 127, for callers that do not run PreTouch (the fast loop of turn.py): the declared sticky cells CELLS {(x, y): colour name} are judged on FRAME exactly as PreTouch._sticky judges
    them. Returns the log lines; raises Refused."""
    pre = PreTouch(None, review=review, route=route, plan_text=plan_text, sticky=cells)
    pre._capture = capture
    pre._sticky(frame)
    return pre.notes


def shocked_gate(frame, route, plan_text, shocked, series=(), review=None):
    """Work order 127 (issue #12), for the fast loop of turn.py: the named shocked cells are judged on FRAME exactly as PreTouch._shocked judges them for spin.sh (each looks shocked on this capture or is
    proven by the series, the series is of this board, no shocked-looking cell is unnamed, the route enters none). Returns the log lines; raises Refused."""
    pre = PreTouch(None, review=review, route=route, plan_text=plan_text, shocked=shocked, shocked_series=series, sticky={})
    pre._shocked(frame)
    return pre.notes


def unclear_ice_seen(seen):
    """The cells with an ice look that is neither clearly iced nor clearly frozen (work order 77 round 2); they refuse."""
    return {cell for cell, kinds in seen.cells.items() if any(s.state == 'unclear_ice' for s in kinds)}


def iced_seen(seen):
    """The cells that the recogniser sees as partly iced (state iced, confident); SEEN is a state_kinds.Recognised (work order 77)."""
    return {cell for cell, kinds in seen.cells.items() if any(s.state == 'iced' and s.confident for s in kinds)}


def iced_answered(review=None, serial=None):
    """(True, '') when the user answered the state iced with a handling that lets the rune dissolve (ICED_HANDLINGS), else (False, reason)."""
    handling, reason = PreTouch(None, review=review, serial=serial)._user_kind_handling('iced')
    if handling is None:
        return False, reason
    return (True, '') if handling in ICED_HANDLINGS else (False, f'the user answered the handling "{handling}" for iced, an iced rune can be dissolved: this check knows {" / ".join(ICED_HANDLINGS)}')


def badge_kind_word(letter):
    sys.path.insert(0, str(PHONE/'tools'))
    import badge_kind
    return badge_kind.WORD.get(letter, letter)


def position_answered(review=None, serial=None):
    """(True, '') when the user answered the state position (yellow brackets) with the ordinary handling, else (False, reason)."""
    handling, reason = PreTouch(None, review=review, serial=serial)._user_kind_handling('position')
    if handling is None:
        return False, reason
    return (True, '') if handling == ORDINARY_HANDLING else (False, f'the user answered the handling "{handling}" for the position brackets, this check only knows "{ORDINARY_HANDLING}"')


def shield_seen(seen):
    """The cells that the recogniser sees as a glass shield (state blessed, confident); SEEN is a state_kinds.Recognised."""
    return {cell for cell, kinds in seen.cells.items() if any(s.state == 'blessed' and s.confident for s in kinds)}


def blessed_answered(review=None, serial=None):
    """(True, '') when the user answered the state blessed (the glass shield, old name shield too) with the ordinary handling, else (False, reason)."""
    handling, reason = PreTouch(None, review=review, serial=serial)._user_kind_handling('blessed')
    if handling is None:
        return False, reason
    return (True, '') if handling == ORDINARY_HANDLING else (False, f'the user answered the handling "{handling}" for the glass shield, this check only knows "{ORDINARY_HANDLING}"')


def frozen_answered(review=None, serial=None):
    """(True, '') when the user answered the state frozen with the handling MOVABLE_HANDLING, else (False, reason)."""
    handling, reason = PreTouch(None, review=review, serial=serial)._user_kind_handling('frozen')
    if handling is None:
        return False, reason
    return (True, '') if handling == MOVABLE_HANDLING else (False, f'the user answered the handling "{handling}" for frozen, this check only knows "{MOVABLE_HANDLING}"')


def require_answers(frame, cells, review=None, serial=None):
    """Raise Refused unless every (x, y, label) cell of the frame has a user-verified answer.

    Used by freeze_live for enhanced runes that the signature gate would otherwise accept alone.
    """
    PreTouch(None, review=review, serial=serial)._require(upscale(frame), cells)
