"""One STATUS line per move, read by code from the frame after the move (work order 56).

STATUS wave=<n or ?> hp=<cur>/<max> (<pct>%) enemy_cd=<list or ?> board=ordinary|special:<cells>|not-a-board
       screen=battle|dialog|result|other changed=<yes/no> combos_seen=<n or ?>

Every field comes from an existing reader (turn.scan: HUD, HP, CD, wave counter, result, dialog; special_cells and marks:
the board). A field that no reader gives is `?`; nothing is guessed. combos_seen is always `?`: the combo counter is gone
after the settle and no reader exists for it. `combos_planned=<n>` is appended when the plan log of the move is known.
`marks=skull:5,0` is appended when a known harmless mark (Pandora skull) is the only special thing on the board.

Offline use: python status.py FRAME.png [--ref BEFORE.png|BEFORE.raw] [--wave N] [--plan-log PLAN.log]
Live use (read-only capture, no touch): python status.py --capture [--ref BEFORE.raw] ...
"""
import argparse
import re
import sys
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

DIM_LIMIT = 60.0      # mean V of the board (normal 145, falling runes 72, VICTORY banner 12)
SPECIAL_LIMIT = 15    # this many special cells or more: board=? (animation or overlay)
CELL_CHANGE = 30.0   # mean colour change (max channel) of a board cell that counts as a changed cell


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
    if data['transition']:
        return 'other'
    return 'battle' if data['hp'] and data['hp'][0] <= data['hp'][1] else 'other'


def wave_of(data):
    seen = data.get('wave_counters') or []
    if len(seen) == 1 and seen[0] is not None and 1 <= seen[0][0] <= seen[0][1]:
        return seen[0][0]
    return None


def read_board(frame):
    """(board text, marks text or None) from a native 540x1170 frame. '?' when a reader refuses."""
    import marks
    import special_cells
    import turn
    try:
        flagged = special_cells.inspect(frame, detail=True)
        found = marks.analyse(frame)
    except (special_cells.Refused, ValueError):
        return '?', None
    if flagged == 'puzzle':
        return 'special:puzzle', None
    cells = {(x, y) for x, y, _ in flagged or []}
    try:
        enhanced, _ = turn.enhanced_marks(frame)
    except Exception:
        enhanced = {}
    cells -= set(enhanced)                       # confirmed enhanced runes play as their base colour
    skulls = set(found.skulls)
    cells -= skulls & cells                      # a Pandora skull: known mark, reported separately
    other = (set(found.noentry) | set(found.locked) | {c for c in (found.go, found.end) if c}) | cells
    if other:
        return 'special:' + '+'.join(f'{x},{y}' for x, y in sorted(other, key=lambda c: (c[1], c[0]))), None
    return 'ordinary', ('skull:' + '+'.join(f'{x},{y}' for x, y in sorted(skulls, key=lambda c: (c[1], c[0])))) if skulls else None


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


def line(data, *, board='?', marks=None, changed='?', wave=None, planned=None, state=None):
    """Format the STATUS line. DATA is a turn.scan() result; BOARD is already judged (ordinary, special:.., not-a-board, ?)."""
    state = state or screen_state(data)
    battle = state == 'battle'
    cd = data.get('enemy_cd') if battle and data.get('cd_complete') else None
    n = wave if wave is not None else wave_of(data)
    if state in ('dialog', 'result', 'other') and board == '?':
        board = 'not-a-board'
    parts = [f'STATUS wave={n if n is not None else "?"}', f'hp={hp_text(data)}',
             f'enemy_cd={",".join(map(str, cd)) if cd else "?"}', f'board={board}', f'screen={state}',
             f'changed={changed}', 'combos_seen=?']
    if planned is not None:
        parts.append(f'combos_planned={planned}')
    if marks:
        parts.append(f'marks={marks}')
    return ' '.join(parts)


def planned_combos(text):
    counts = [t[7:] for s in text.splitlines() if s.startswith('[TOS] SOLVE ') for t in s.split() if t.startswith('combos=')]
    return counts[0] if len(counts) == 1 and re.fullmatch('[0-9]{1,2}', counts[0]) else None


def build(frame, reader, *, before=None, wave=None, plan_text=None):
    """The whole STATUS line for one frame (offline or a fresh capture)."""
    import turn
    small = small_frame(frame)
    data = turn.scan(small, reader)
    state = screen_state(data)
    if state == 'battle' and board_dim(small):
        state = 'other'   # a banner (VICTORY, DEFEAT) dims the board: not a board to play
    board, marks = read_board(small) if state == 'battle' else ('not-a-board' if state in ('dialog', 'result', 'other') else '?', None)
    if state == 'battle' and board.startswith('special:') and board.count('+') + 1 >= SPECIAL_LIMIT:
        board = '?'   # most cells special: an animation or an overlay, not a judgement
    changed = board_changed(before, small) if before is not None else '?'
    return line(data, board=board, marks=marks, changed=changed, wave=wave,
                planned=planned_combos(plan_text) if plan_text else None, state=state)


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
    p.add_argument('--capture', action='store_true', help='Capture a native frame (read only, like drag.py) instead of reading FRAME.')
    p.add_argument('--ref', type=Path, help='Frame before the move (for changed=).')
    p.add_argument('--wave', type=int)
    p.add_argument('--plan-log', type=Path, help='Solver log of the move (for combos_planned=).')
    a = p.parse_args(argv)
    if a.capture == (a.frame is not None):
        p.error('Give FRAME or --capture.')
    import drag
    import screen
    frame = drag.raw_frame(drag.capture_raw(drag.adb_command())) if a.capture else load(a.frame)
    before = load(a.ref) if a.ref else None
    text = a.plan_log.read_text(encoding='utf-8-sig', errors='replace') if a.plan_log and a.plan_log.is_file() else None
    print(build(frame, screen.engine(), before=before, wave=a.wave, plan_text=text))
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception as error:   # a status line must never block the caller: say what failed
        print(f'STATUS wave=? hp=? enemy_cd=? board=? screen=? changed=? combos_seen=? error={type(error).__name__}', file=sys.stderr)
        sys.exit(1)
