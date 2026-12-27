"""One STATUS line per move, read by code from the frame after the move (work order 56).

STATUS wave_changed=<yes|no|unsure> [bar_changed=yes] [sub_wave=<ended|unknown>] [wave_seen=<n>] [wave=<n/total>] hp=<cur>/<max> (<pct>%) enemy_hp=<pct%,..|-|?> enemy_cd=<list or ?>
       board=ordinary|special:<cells; a frozen rune is frozen@c,r, a partly iced rune iced@c,r, a glass shield shield@c,r, enhanced race runes (eye badge) badge:N or badge@c,r, a badge with an unsure colour badge?@c,r, a badge of a race that has no example badge_other:N or badge_other@c,r>|not-a-board screen=battle|dialog|result|other changed=<yes/no> combos_seen=<n or ?>
       [defender=<kind>] [judge_used=<n>]

judge_used=<n> (work order 79, only when n > 0): the turn used n PROVISIONAL judge answers (not confirmed by the user). Each use is also a line in actions.log and in
review/provisional-use.jsonl; `python phone/tools/judge.py pending` lists the answers for the user to confirm, `judge.py flagged` the moves to look at after a `wrong`.

defender=<kind> (work order 72, only on a battle screen): the skill icon next to the enemy (defender.py): none, combo_floor:N, combo_exact:N,
colour_shield:d,l, five_colour, clear_all:f, first_no:g, first_no_colour (the crossed swords: a stop, the colour is in the dialog), convert (with its crest), convert_unread (a conversion whose crest was not read: a stop), sticky, shock, lock:g, puzzle, start_end, time_cut, disguise, light_cross, unknown. `unknown` is never `none`: it is an icon
that is covered by an effect or a number, not known, or a look-alike. Read the picture when it says puzzle, start_end, time_cut, sticky, shock, disguise, light_cross or unknown.

Every field comes from an existing reader (turn.scan: HUD, HP, CD, wave counter, result, dialog; special_cells and marks:
the board; enemy.py: the enemy HP bars and the enemy picture). A field that no reader gives is `?`; nothing is guessed.
combos_seen (work order 66) is the highest number of the combo counter (combo.py) on the frames of the post-drag capture
sequence; `?` when no frame of the sequence shows the counter (it is on screen only during the dissolve and about 2 s after the
last combo; a late or sparse sequence can miss it, so the number is a lower bound). `combos_planned=<n>` is
appended when the plan log of the move is known. `marks=skull:5,0` is appended when a known harmless mark (Pandora skull)
is the only special thing on the board. `marks=position:0,4+5,4` (work order 77) lists the cells inside yellow position brackets
(符石轉光, information only: the rune inside plays as its colour; the line says nothing about a plan); several marks are joined with `;`.

wave_changed=yes|no|unsure [bar_changed=yes] (work orders 90 and 118) is the ONE wave signal and is on EVERY line: the frame against the frame before the move (--ref, else the state of the run folder:
wave-state.json), from the enemy bars, the enemy picture, a bar back at full, the counter and a banner (wave_change.py, which has the rules). `unsure` is the answer whenever a signal cannot decide (no frame
to compare with, a dialog, a banner, an error): a missed change is the dangerous error. `no` on the result screen: the battle is over. wave_seen=N (only with --run DIR; spin.sh passes it) counts the
changes seen (starts at 1). With --run, after yes or unsure, the lines WAVE_CHANGED and READ_DEFENDER come above the STATUS line, and the next arena move is refused until the operator names the defender in a
step of its own: `status.py --capture --run DIR --defender NAME` (or unlisted) for the screen in front of you. The FIRST wave of an arena battle needs that step too (work order 118: the default; the arena
is seen on the frame, --arena is not necessary). A read on a dialog, a dark board, an open choice of a skill, a banner, a result screen or without --run is not recorded: the line READ_NOT_RECORDED says why.

sub_wave=ended|unknown (work order 126, issue #80) is the answer of the enemy HP bars, from EVERY bar of every enemy (enemy.hp_stack: an enemy has one bar or two, the upper one is the active one).
Each HP bar is a sub-wave. `ended`: one enemy less, the upper bar of a two-bar enemy is gone, a bar is empty, or a bar is full again. `unknown`: a bar cannot be read on one of the two frames (`?` in
enemy_hp: a piece behind an effect is never a number and never `same`), bars at other places, a bar that rose, or (after a move that changed the board) a bar that was full before and is full after: no
damage, or a bar that ended in one move with a full one behind it, look the same. Nothing is printed when the bars say `same` (every bar still there, readable, none higher), when the wave changed
(wave_changed=yes), and when no two frames were compared. bar_changed=yes is the case "the next bar of the SAME enemy" (the upper bar gone, or a damaged bar full again) and comes with sub_wave=ended.
sub_wave= is information for the operator and the stop of the automatic play of the phone app; spin.sh does not stop on it. In the arena the next bar of the same enemy and a bar that cannot be read make
wave_changed=unsure (READ_DEFENDER): a bar that is full again is the only sign of a second defender of the same kind.

wave=n/total is only the NUMBER of the wave, never a signal of a change; it is left out when it is not known (the settled battle screen has no wave counter: that is a banner at the start of a wave). It is
printed when the counter is on the frame, when the caller identified the wave on this frame (turn.py: wave book), or when the wave was given (--wave N[/TOTAL]) and wave_changed=no.

board=special:selection_prompt (work order 118): the game waits for the choice of a skill, not for a move (selection_prompt.py). The line SELECTION_PROMPT above the STATUS line says what to do; plan nothing.
board=special:start_buoy@C,R or special:start_buoy@slotN (issue #94): the 起動浮標 is on the board cell C,R (free custom stage) or on the portrait of slot N, and the rest of the board is dimmed until the
touch. The next drag must start there, and the checks of spin.sh and turn.py refuse such a board. The other special cells follow the word.
A dark board (a story dialog over the board, a fade, a menu page) is `screen=other board=not-a-board ... other=board_dark` (issue #94): no rune is read. Look at the picture, and capture again when it is clear.
enemy_hp: the fill of each enemy HP bar left to right (`100%,40%`; `0%` = dying), `-` on a screen without enemies.
  A boss with two bars prints `ACTIVE+NEXT` (work order 117): `12%+100%` = the active upper bar has 12 percent, a full bar follows; `?+100%` = the active bar is not readable.
  `?` for one bar: an effect or a banner hides a part of it, so the percentage is not known: read the picture before you decide about the kill move. An enemy with three bars has `?` for the active one.
  Issue #80: a bar behind a ring or a glow is read from its two gold ends (bar_ends.py). The wave signal does not use that reading: `sub_wave=unknown` can stand beside a number.
screen=dialog adds `dialog=<text>`, screen=result adds `result=<name>` (戰鬥結算 when its title is read, else complete).

The free custom stage (召喚師自設關卡, preview; work order 133) has the key 離開預覽 at the top left of the battle screen. The picture of the key at its place is read (screen.preview_key), never its text alone.
Bright: the game waits for a move; the label of the key is no dialog word, every other dialog word still gives screen=dialog. Dim: the game takes no move, so the screen is never `battle`: a dialog with a button
text is screen=dialog, all else (a popup without a button, the banner of a wave, the drag, the dissolve, GAME OVER) is `screen=other board=not-a-board ... other=preview_busy`: wait and capture again. The choice
of a skill keeps board=special:selection_prompt. A read step counts on the bright key only.

Offline use: python status.py FRAME.png [--ref BEFORE.png|BEFORE.raw] [--wave N[/TOTAL]] [--plan-log PLAN.log]
Live use (read-only capture, no touch): python status.py --capture [--ref BEFORE.raw] ...
spin.sh passes the env TOS_WAVE=N[/TOTAL] as --wave.
"""
import argparse
import base64
import functools
import json
import re
import sys
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

DIM_LIMIT = 60.0      # mean V of the board (normal 145, falling runes 72, VICTORY banner 12)
SPECIAL_LIMIT = 15    # this many special cells or more: board=? (animation or overlay)
PROMPT_BOARD = 'special:selection_prompt'
DARK_BOARD = 'dark'   # issue #94: what read_board says about a board on which every cell is `Dim` (work order 116). `build` makes `screen=other other=board_dark` of it
CELL_CHANGE = 30.0   # mean colour change (max channel) of a board cell that counts as a changed cell
BADGE_RING = 25.0     # issue #163: mean RGB difference of a cell from the ring of the race badge: 18 at most on the recorded human and dragon badges; in 3,800 recorded frames each cell below this limit had a badge


UNKNOWN = dict(warnings=None, result=False, dialog=[], buttons=[], transition=False, hp=None, enemy_cd=None, cd_complete=False)


def small_frame(frame):
    if frame.shape == (1170, 540, 3):
        return frame
    if frame.shape == (2340, 1080, 3):
        return cv2.resize(frame, (540, 1170), interpolation=cv2.INTER_AREA)
    raise ValueError('Expected a 540x1170 or 1080x2340 capture.')


def screen_state(data):
    """battle | dialog | result | other | ? from one turn.scan() result."""
    if data['warnings'] is None:
        return '?'
    if data['result']:
        return 'dialog' if data['dialog'] or data['warnings'] or set(data['buttons']) - {'返回選單', '戰鬥準備'} else 'result'
    if data['warnings'] or data['dialog'] or data['buttons']:
        return 'dialog'
    if data['transition'] or data.get('preview') == 'busy':   # work order 133: on the free stage a dim key 離開預覽 says that the game takes no move: never a battle screen
        return 'other'
    return 'battle' if data['hp'] and data['hp'][0] <= data['hp'][1] else 'other'


def counter_of(data):
    """(n, total) of the single valid wave counter on the frame, else None."""
    seen = data.get('wave_counters') or []
    if len(seen) == 1 and seen[0] is not None and 1 <= seen[0][0] <= seen[0][1]:
        return tuple(seen[0])
    return None


def wave_of(data):
    found = counter_of(data)
    return found[0] if found else None


def parse_wave(text):
    """'3' or '3/6' -> (3, None) or (3, 6)."""
    m = re.fullmatch(r'([0-9]{1,2})(?:/([0-9]{1,2}))?', text or '')
    if not m or int(m[1]) < 1 or (m[2] and not 1 <= int(m[1]) <= int(m[2])):
        raise ValueError('Give the wave as N or N/TOTAL, e.g. 2/6.')
    return int(m[1]), int(m[2]) if m[2] else None


def wave_text(state, counter, wave, total, changed, verified):
    """The NUMBER of the wave for wave=, or None when it is not known (work order 118: a number only, never a change signal). COUNTER: (n, total) read from the frame. WAVE/TOTAL: given by the
    caller (VERIFIED: the caller identified it on this frame; otherwise it is only the wave of the move before, shown while the enemy is the one of the frame before the move: review 56 refused
    to show a wave that is only the command line). CHANGED: the one wave signal (wave_change: yes, no or unsure)."""
    if state == 'result':
        return None
    if counter:
        return f'{counter[0]}/{counter[1]}'
    if wave is not None and (verified or changed == 'no'):   # a wave the caller only declares needs the enemy of the earlier frame
        return f'{wave}/{total}' if total else str(wave)
    return None


def _frozen_cells(frame):
    """The cells that look frozen (state_kinds, kind frozen); an unreadable frame gives none (the reader above judges it)."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[4] / 'phone' / 'tools'))
    try:
        import state_kinds
        return {c for c, kinds in state_kinds.recognise(frame).cells.items() if any(s.state == 'frozen' and s.confident for s in kinds)}
    except Exception:
        return set()


def _ice_cells(frame):
    """Work order 77: ({clearly iced cells}, {unclear ice cells}) of state_kinds: iced = 凍結, the rune still shows on top, it can be dissolved; unclear = a look between
    iced and frozen (round 2: it refuses). An unreadable frame gives none."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[4] / 'phone' / 'tools'))
    try:
        import state_kinds
        seen = state_kinds.recognise(frame).cells
        return ({c for c, kinds in seen.items() if any(s.state == 'iced' and s.confident for s in kinds)},
                {c for c, kinds in seen.items() if any(s.state == 'unclear_ice' for s in kinds)})
    except Exception:
        return set(), set()


def _shield_cells(frame):
    """Work order 74: the cells that look like a glass shield (加護, state_kinds kind blessed); an unreadable frame gives none."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[4] / 'phone' / 'tools'))
    try:
        import state_kinds
        return {c for c, kinds in state_kinds.recognise(frame).cells.items() if any(s.state == 'blessed' and s.confident for s in kinds)}
    except Exception:
        return set()


@functools.lru_cache(maxsize=1)
def _badge_ring():
    """(the RGB values of the badge box, the mask of its ring, the top left corner of the box in a cell of 90 pixels) of phone/tools/badge-template.json."""
    data = json.loads((Path(__file__).resolve().parents[4] / 'phone' / 'tools' / 'badge-template.json').read_text(encoding='utf-8'))
    box, (cx, cy), (inner, outer) = data['box'], data['centre'], data['ring']
    y, x = np.mgrid[box['row0']:box['row0'] + box['rows'], box['col0']:box['col0'] + box['cols']]
    far = np.hypot(x - cx, y - cy)
    return np.frombuffer(base64.b64decode(data['rgb_base64']), np.uint8).reshape(box['rows'], box['cols'], 3).astype(np.int16), (inner <= far) & (far <= outer), (box['row0'], box['col0'])


def _badge_rings(frame):
    """Issue #163: the cells of a 540x1170 frame with the ring of the race badge, whatever emblem is in it. The badge reader (phone/badge-runes.js) knows the eye and the butterfly. A rune with another emblem
    (the head of a human, of a dragon) keeps its plain reading there, and STATUS called such a board `ordinary`. For this line only: no check before a touch reads it."""
    import drag
    want, ring, (top, left) = _badge_ring()
    board = cv2.cvtColor(drag.board(frame), cv2.COLOR_BGR2RGB)
    look = lambda x, y: board[90 * y + top:90 * y + top + want.shape[0], 90 * x + left:90 * x + left + want.shape[1]].astype(np.int16)   # noqa: E731
    return {(x, y) for y in range(5) for x in range(6) if np.abs(look(x, y) - want)[ring].mean() < BADGE_RING}


def read_board(frame):
    """(board text, marks text or None) from a native 540x1170 frame. '?' when a reader refuses. Issue #94: a board with the start buoy has its own word in front of its special cells (`start_buoy@C,R`,
    `start_buoy@slotN`): the cell readers call such a board `ordinary`, or they list the dimmed cells."""
    import marks
    text, known = _read_cells(frame)
    if text in (PROMPT_BOARD, DARK_BOARD):
        return text, known
    slot, cell = marks.find_buoy(frame) if marks.buoy_dimmed(frame) else None, marks.buoy_cell(frame)
    if not slot and not cell:
        return text, known
    at = f'slot{slot}' if slot else f'{cell[0]},{cell[1]}'
    cells = text.removeprefix('special:').split('+') if text.startswith('special:') else []
    return 'special:' + '+'.join([f'start_buoy@{at}'] + ([c for c in cells if c != at] if len(cells) < SPECIAL_LIMIT - 1 else [])), known   # most cells special: the dimming, not a judgement


def _read_cells(frame):
    """The answer of the cell readers (read_board)."""
    import marks
    import selection_prompt
    import special_cells
    import turn
    sys.path.insert(0, str(Path(__file__).resolve().parents[4] / 'phone' / 'tools'))
    import badge_kind
    if selection_prompt.read(frame).state:   # work order 118: before any cell reader: with chosen columns the readers called such a board `ordinary` (phone-heart s4, s5)
        return PROMPT_BOARD, None
    try:
        flagged = special_cells.inspect(frame, detail=True)
        found = marks.analyse(frame)
    except (special_cells.Refused, ValueError):
        return '?', None
    if flagged == 'puzzle':
        return 'special:puzzle', None
    if flagged and len(flagged) == 30 and all(label == 'Dim' for _, _, label in flagged):
        return DARK_BOARD, None
    cells = {(x, y) for x, y, _ in flagged or []}
    labels = {(x, y): label for x, y, label in flagged or []}
    try:
        enhanced, _ = turn.enhanced_marks(frame)
    except Exception:
        enhanced = {}
    cells -= set(enhanced)                       # confirmed enhanced runes play as their base colour
    badges = special_cells.badges_of(frame)      # work order 85: the eye-badge runes (kind race_badge) from the SAME node run: `badge:30` or `badge@c,r`, `badge?@c,r` when the colour is not confident
    cells -= set(badges.refused) | set(badges.accepted)
    frozen = _frozen_cells(frame)                # work order 73: ice mounds (state_kinds): `frozen@x,y`, answered or not
    cells -= frozen
    shield = _shield_cells(frame)                # work order 74: glass shields (state_kinds): `shield@x,y`, answered or not
    cells -= shield
    iced, unclear = _ice_cells(frame)            # work order 77: partly iced runes (凍結, state_kinds): `iced@x,y`, answered or not; `ice?@x,y`: neither iced nor frozen (refuses)
    plus = lambda c: c in labels and re.fullmatch(r'[A-Za-z]+\+', labels[c])   # noqa: E731  the `+` that the reader reads from ice
    odd = {c for c in iced if c in labels and not plus(c)}   # round 2: an iced rune with another reader flag stays a plain special cell
    iced -= odd
    cells -= iced | unclear
    skulls = set(found.skulls)
    cells -= skulls & cells                      # a Pandora skull: known mark, reported separately
    # work order 77: yellow position brackets: information only, `marks=position:c,r`. Round 2: the rune inside is judged as usual: a bracket cell with a skull
    # or another reader flag stays a special cell (an iced rune inside brackets may carry the reader's `+`).
    position = {c for c in found.position if c not in skulls and (c not in labels or c in iced)}
    cells |= set(found.position) - position
    cells -= position
    order = lambda c: (c[1], c[0])   # noqa: E731
    marks_text = ';'.join(part for part in (
        ('skull:' + '+'.join(f'{x},{y}' for x, y in sorted(skulls, key=order))) if skulls else '',
        ('position:' + '+'.join(f'{x},{y}' for x, y in sorted(position, key=order))) if position else '') if part) or None
    other = (set(found.noentry) | set(found.locked) | {c for c in (found.go, found.end) if c}) | cells
    badge_words = badge_kind.status_words(badges)
    others = sorted(_badge_rings(frame) - other - skulls - frozen - shield - iced - unclear - set(badges.accepted) - set(badges.refused) - set(badges.unsure), key=order)   # issue #163
    badge_words += [f'badge_other:{len(others)}'] if len(others) > 6 else [f'badge_other@{x},{y}' for x, y in others]
    if other or frozen or shield or iced or unclear or badge_words:
        return 'special:' + '+'.join([f'{x},{y}' for x, y in sorted(other, key=order)] + [f'frozen@{x},{y}' for x, y in sorted(frozen, key=order)]
                                     + [f'iced@{x},{y}' for x, y in sorted(iced, key=order)] + [f'ice?@{x},{y}' for x, y in sorted(unclear, key=order)]
                                     + [f'shield@{x},{y}' for x, y in sorted(shield, key=order)] + badge_words), (
            ('position:' + '+'.join(f'{x},{y}' for x, y in sorted(position, key=order))) if position else None)   # the skull is not named in a special board (as before work order 77)
    return 'ordinary', marks_text


def board_changed(before, after):
    """yes/no/? : did any board cell change its mean colour (frames of any of the two capture sizes)."""
    try:
        import drag
        a, b = (drag.board(small_frame(f)) for f in (before, after))
    except ValueError:
        return '?'
    def means(board):
        return cv2.resize(board, (6, 5), interpolation=cv2.INTER_AREA).astype(np.float32)
    return 'yes' if float(np.abs(means(a) - means(b)).max(axis=2).max()) > CELL_CHANGE else 'no'


def board_dim(frame):
    """True if the board is dimmed (banner over it). Measured on arena-1209: normal boards V mean 145, a VICTORY banner 12."""
    import drag
    return float(cv2.cvtColor(drag.board(frame), cv2.COLOR_BGR2HSV)[..., 2].mean()) < DIM_LIMIT


def hp_text(data):
    hp = data.get('hp')
    if not hp or hp[0] > hp[1] or hp[1] <= 0:
        return '?'
    return f'{hp[0]}/{hp[1]} ({100 * hp[0] / hp[1]:.0f}%)'


def screen_names(data, state):
    """`dialog=..` / `result=..` / `other=..` of the screen (no spaces, no `=` inside), or None."""
    def word(text):
        return re.sub(r'[\s=]+', '', text)[:20]
    if state == 'result':
        return 'result=' + ('戰鬥結算' if data.get('result_title') else 'complete')
    if state == 'other' and data.get('preview') == 'busy':
        return 'other=preview_busy'
    if state == 'other' and data.get('board_dark'):
        return 'other=board_dark'
    if state == 'dialog':
        found = [*(data.get('dialog') or []), *(data.get('warnings') or []), *(data.get('buttons') or [])]
        names = list(dict.fromkeys(word(t) for t in found if word(t)))
        return 'dialog=' + ('+'.join(names[:3]) if names else '?')
    return None


def defender_text(frame):
    """`defender=` value (work order 72): the kind of the defender's skill icon on a battle frame (defender.py), `?` when it cannot be read."""
    try:
        import defender
        return defender.read(frame).label
    except Exception:
        return '?'


def defender_info(frame):
    """`defender_info=` value (work order 86 round 3): what the label does not say: the dots of a shield (information, not proven as the demand) and the greyed signs
    (`ignored:puzzle:proven`), joined by `|`; '' when there is none or the frame cannot be read."""
    try:
        import defender
        return defender.note_of(defender.read(frame).as_dict())
    except Exception:
        return ''


NO_SIGNAL = 'wave_changed=unsure'   # work order 118: a line without a judged frame never says that the wave is the same
UNREADABLE = f'STATUS {NO_SIGNAL} hp=? enemy_hp=? enemy_cd=? board=? screen=? changed=? combos_seen=?'   # the line of an error (spin.sh and turn.py print the same)


def line(data, *, board='?', marks=None, changed='?', wave=None, planned=None, state=None, total=None,
         enemy_hp=None, verified=False, combos=None, defender=None, judge=None, defender_note=None, charged=None, wave_info=None, charged_unknown=None):   # CHARGED only for a team with 心動值 (status.py --charged): another team has red hair and red frames
    """Format the STATUS line. DATA is a turn.scan() result; BOARD is already judged (ordinary, special:.., not-a-board, ?).
    WAVE/TOTAL/VERIFIED: see wave_text. WAVE_INFO: the one wave signal as text (`wave_changed=yes wave_seen=2`, wave_change.py); without it `wave_changed=unsure`. ENEMY_HP: enemy.hp_text().
    COMBOS: the highest counter number on the post-drag frames (combo.seen), or None.
    JUDGE: the number of PROVISIONAL judge answers that this turn used (work order 79); `judge_used=N` is appended only when N > 0."""
    state = state or screen_state(data)
    battle = state == 'battle'
    cd = data.get('enemy_cd') if battle and data.get('cd_complete') else None
    if state in ('dialog', 'result', 'other') and board == '?':
        board = 'not-a-board'
    shown_hp = enemy_hp if battle and enemy_hp else ('-' if state in ('dialog', 'result', 'other') else '?')
    signal = wave_info or ('wave_changed=no' if state == 'result' else NO_SIGNAL)
    number = wave_text(state, counter_of(data), wave, total, signal.split()[0].partition('=')[2], verified)
    parts = ['STATUS ' + signal, *([f'wave={number}'] if number else []), f'hp={hp_text(data)}',
             f'enemy_hp={shown_hp}', f'enemy_cd={",".join(map(str, cd)) if cd else "?"}', f'board={board}', f'screen={state}',
             f'changed={changed}', f'combos_seen={combos if combos is not None else "?"}']
    if planned is not None:
        parts.append(f'combos_planned={planned}')
    if marks:
        parts.append(f'marks={marks}')
    named = screen_names(data, state)
    if named:
        parts.append(named)
    if defender is not None and battle:
        parts.append(f'defender={defender}')   # the kind of the defender's skill icon (work order 72); only on a battle screen
        if defender_note:
            parts.append(f'defender_info={defender_note}')   # work order 86 round 3: shield dots (information) and greyed signs; only when there are some
    if charged and battle:
        parts.append('charged=' + ','.join(map(str, charged)))   # work order 89: the attacker slots (1, 2, 6) whose portrait glows (心動值 100 or more): still_charged after a launch, banked otherwise
    if charged_unknown and battle:
        parts.append('charged_unknown=' + ','.join(map(str, charged_unknown)))   # work order 94: slot 6 (十香) between the looks or without art: neither charged nor not charged; count steps, or read her dialog
    if judge:
        parts.append(f'judge_used={judge}')   # work order 79: this turn played on a judge answer that the user has not confirmed (judge.py pending lists them)
    return ' '.join(parts)


def planned_combos(text):
    counts = [t[7:] for s in text.splitlines() if s.startswith('[TOS] SOLVE ') for t in s.split() if t.startswith('combos=')]
    return counts[0] if len(counts) == 1 and re.fullmatch('[0-9]{1,2}', counts[0]) else None


def charged_slots(small):
    """The attacker slots whose portrait glows on this frame (taps.glowing_slots), [] when the frame has no portrait row to read, ['?'] when a portrait lies between dark and glowing (issue #38)."""
    try:
        import taps
        return ['?'] if taps.unsure_slots(small) else taps.glowing_slots(small)
    except (ImportError, ValueError, IndexError):
        return []


def charged_unknown(small):
    """Work order 94: [6] when the portrait of 十香 is neither plain nor glowing (taps.tohka_state), else []."""
    try:
        import taps
        return taps.unknown_slots(small)
    except (ImportError, ValueError, IndexError):
        return []


def not_recorded(why):
    """Work order 118 (review 90): the line for a --defender that did not count as a read."""
    return (f'READ_NOT_RECORDED: {why}. The next arena move stays refused. Close the dialog, wait for the settled battle screen of the defender that you read, then run '
            '`status.py --capture --run RUN_DIR --defender NAME` again.')


def wave_signal(run_dir, small, before, data, state, read=None, arena=False, moved=None, icon=None):
    """Work order 90: (the `wave_changed=... wave_seen=N` text, the lines to print before the STATUS line) for a frame of the run folder RUN_DIR. A result screen is `no` and closes the battle: the
    next arena battle in this folder starts unread (work order 118); a banner or a loading screen is `unsure` and leaves a pending read; a dialog or another screen is `unsure` and does not touch the
    state. READ: the operator read the defender of THIS screen (--defender NAME). It counts on a settled battle screen only; anywhere else the line READ_NOT_RECORDED says why. MOVED: False when
    the board of BEFORE did not change (no move was played between the two frames: a dry run); None: wave_change.update decides. ICON: the `defender=` label of the frame when the
    caller has read it: it is kept in the state beside the fingerprint (work order 126: the planning capture of the next move is compared with both). Issue #94: a frame on which the game waits for the
    choice of a skill is judged as before, but a read does not count on it (the service of the app calls this function too)."""
    import selection_prompt
    import wave_change
    seen = lambda: (wave_change.load_state(run_dir) or {}).get('wave_seen', 1)   # noqa: E731
    if state == 'battle':
        verdict, saved = wave_change.update(run_dir, small, before=before, banner=bool(data.get('transition')), arena=arena, moved=moved, icon=icon)
        prompt = bool(read and selection_prompt.read(small).state)
        if read and not data.get('transition') and not prompt:   # no READ_DEFENDER now, the next move may go on
            wave_change.acknowledge(run_dir, read)
            return f'{verdict.text()} wave_seen={saved["wave_seen"]}', []
        lines = [not_recorded('the game waits for the choice of a skill (SELECTION_PROMPT)' if prompt else 'a banner or a loading screen is on the frame')] if read else []
        return f'{verdict.text()} wave_seen={saved["wave_seen"]}', lines + wave_change.read_lines(verdict, saved)
    if state == 'result':
        count = seen()
        wave_change.battle_over(run_dir)   # no next wave to read; the next battle has a first wave
        return f'wave_changed=no wave_seen={count}', [not_recorded('the result screen is on the frame: the battle is over')] if read else []
    if data.get('transition'):
        verdict, saved = wave_change.Verdict('unsure', 'the banner or the loading screen of the next defender is on the screen'), wave_change.load_state(run_dir) or wave_change.new_state()
        saved['pending_read'] = True   # also for a folder without a state (review 90 round 1, Low)
        saved['touch_pending'] = False
        wave_change.save_state(run_dir, saved)
        lines = [not_recorded('a banner or a loading screen is on the frame: the text of the next defender cannot be read there')] if read else []
        return f'{verdict.text()} wave_seen={saved["wave_seen"]}', lines + wave_change.read_lines(verdict, saved)
    return f'{NO_SIGNAL} wave_seen={seen()}', [not_recorded(f'the screen is `{state}`, not a settled battle screen')] if read else []


def build(frame, reader, *, before=None, wave=None, total=None, plan_text=None, also=(), charged_on=False, run_dir=None, notes=None, read=None, arena=False):
    """The whole STATUS line for one frame (offline or a fresh capture). ALSO: more frames of the post-drag sequence (for combos_seen)."""
    import combo
    import enemy
    import selection_prompt
    import turn
    small = small_frame(frame)
    data = turn.scan(small, reader)
    state = screen_state(data)
    if state == 'battle' and board_dim(small) and not selection_prompt.read(small).state:
        state = 'other'   # a banner (VICTORY, DEFEAT) dims the board: not a board to play (a selection prompt over barred runes is dark too: gods-night/pc/w7e)
    board, marks = read_board(small) if state == 'battle' else ('not-a-board' if state in ('dialog', 'result', 'other') else '?', None)
    if state == 'battle' and board.startswith('special:') and board.count('+') + 1 >= SPECIAL_LIMIT:
        board = '?'   # most cells special: an animation or an overlay, not a judgement
    if board == DARK_BOARD:   # issue #94: the HP strip of a story dialog stays readable, so `state` was `battle` and a read step counted there
        state, board, data = 'other', 'not-a-board', dict(data, board_dark=True)
    changed = board_changed(before, small) if before is not None else '?'
    battle = state == 'battle'
    if notes is not None and board == PROMPT_BOARD:
        notes.append('SELECTION_PROMPT ' + selection_prompt.problem(small))
    wave_info = None
    icon = defender_text(small) if battle else None
    if run_dir is not None:
        wave_info, extra = wave_signal(run_dir, small, small_frame(before) if before is not None else None, data, state, read, arena, moved=False if changed == 'no' else None,
                                       icon=None if icon == '?' else icon)
        if notes is not None:
            notes.extend(extra)
    elif battle and before is not None:   # work order 118: the same signal without a run folder
        import wave_change
        wave_info = wave_change.judge_frames(small_frame(before), small, banner=bool(data.get('transition')), arena=arena, moved=changed != 'no').text()
    return line(data, board=board, marks=marks, changed=changed, wave=wave, total=total,
                enemy_hp=enemy.hp_text(small) if battle else None,
                planned=planned_combos(plan_text) if plan_text else None, state=state, combos=combo.seen([small, *also]),
                defender=icon, defender_note=defender_info(small) if battle else None,
                charged=charged_slots(small) if battle and charged_on else None, wave_info=wave_info,
                charged_unknown=charged_unknown(small) if battle and charged_on else None)


def parse_wave_arg(text):
    try:
        return parse_wave(text)
    except ValueError as error:
        raise argparse.ArgumentTypeError(str(error)) from error


def load(path):
    import drag
    path = Path(path)
    if path.suffix.lower() == '.raw':
        return drag.raw_frame(path.read_bytes())
    import screen
    return screen.read_frame(path)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    p.add_argument('frame', nargs='?', type=Path)
    p.add_argument('--charged', action='store_true', help='Work order 89: add charged=SLOTS (the attacker portraits that glow; ? when the picture does not decide). Only for a 心動值 team (1-29): another team gives false readings.')
    p.add_argument('--capture', action='store_true', help='Capture a native frame (read only, like drag.py) instead of reading FRAME.')
    p.add_argument('--ref', type=Path, help='Frame before the move (for changed=).')
    p.add_argument('--wave', type=parse_wave_arg, metavar='N[/TOTAL]', help='The wave of the move before (see wave=n/total above).')
    p.add_argument('--plan-log', type=Path, help='Solver log of the move (for combos_planned=).')
    p.add_argument('--also', type=Path, nargs='*', default=[], help='More frames of the post-drag sequence (for combos_seen=).')
    p.add_argument('--run', type=Path, metavar='DIR', help='Work order 90: the run folder. wave_changed= compares with --ref, else with the state of the folder (wave-state.json); adds wave_seen=N and prints WAVE_CHANGED and READ_DEFENDER above the line after a change, and on the first wave of an arena battle.')
    p.add_argument('--arena', action='store_true', help='Work order 90: an arena battle: print the entry of the defender list (defender_list.py) that the icon points to, or READ_DEFENDER, above the STATUS line. With --run the arena is also seen on the frame (work order 118).')
    p.add_argument('--defender', metavar='NAME', help='Work order 90: the defender the operator read (a name or key of defender_list.py list, or unlisted): its entry is printed above the STATUS line.')
    p.add_argument('--named', metavar='NAME', help='Issue #115: the defender that spin.sh --defender named for the move that was just played. While wave_changed=no its entry is printed and not READ_DEFENDER. It is never a read: after yes or unsure it counts for nothing.')
    a = p.parse_args(argv)
    if a.capture == (a.frame is not None):
        p.error('Give FRAME or --capture.')
    import drag
    import screen
    frame = drag.raw_frame(drag.capture_raw(drag.adb_command())) if a.capture else load(a.frame)
    before = load(a.ref) if a.ref else None
    text = a.plan_log.read_text(encoding='utf-8-sig', errors='replace') if a.plan_log and a.plan_log.is_file() else None
    wave, total = a.wave or (None, None)
    notes = []
    if a.defender:   # a name that no entry has stops here, before the state of the run folder is touched
        import defender_list
        try:
            defender_list.next_lines(None, a.defender)
        except defender_list.ListError as error:
            print(error, file=sys.stderr)
            return 2
    import wave_change
    arena = bool(a.arena or a.defender or (a.run and wave_change.arena_seen(small_frame(frame))))   # work order 118: in an arena battle the wave gate is the default
    status_line = build(frame, screen.engine(), before=before, wave=wave, total=total, plan_text=text,
                        also=[small_frame(load(path)) for path in a.also], charged_on=a.charged, run_dir=a.run, notes=notes, read=a.defender, arena=arena)
    if arena:   # work order 90: the defender list prints the next instruction; READ_DEFENDER when it cannot name the defender
        import defender_list
        label = re.search(r' defender=(\S+)', status_line)
        same = a.named and not a.defender and status_line.startswith('STATUS wave_changed=no ')   # issue #115: the enemy that was named for the move before
        try:
            if same and label is None:
                listed, ask = [], False   # the result screen: no enemy is there
            else:
                listed, _, ask = defender_list.next_lines(label[1] if label else None, a.named if same else a.defender)
        except defender_list.ListError as error:
            print(error, file=sys.stderr)
            return 2
        if ask and any(n.startswith('READ_DEFENDER') for n in notes):
            listed = []   # the wave signal already says it
        notes.extend(listed)
        unread = wave_change.unread(a.run) if a.run and ' screen=battle ' in status_line else None
        if unread and not any(n.startswith('READ_DEFENDER') for n in notes):   # work order 118: the first wave of the battle (or a pending read of an earlier line)
            notes.append(wave_change.unread_line(unread))
    if a.defender and not a.run:
        notes.append(not_recorded('no --run RUN_DIR was given, so there is no run folder to record it in'))
    for note in notes:
        print(note)
    print(status_line)   # the STATUS line stays the LAST line (spin.sh reads it with tail -n 1)
    return 0


if __name__ == '__main__':
    # Review 63 M3: result=戰鬥結算 and dialog=<Chinese words> need UTF-8; the Windows default (cp1252) made the line an error.
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
    try:
        sys.exit(main())
    except Exception as error:   # a status line must never block the caller: say what failed
        print(f'{UNREADABLE} error={type(error).__name__}', file=sys.stderr)
        sys.exit(1)
