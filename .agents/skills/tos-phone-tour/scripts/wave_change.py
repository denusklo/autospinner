"""Wave-change signal that does not need the wave number (work order 90, item 2). Reads frames only; no device, no input, no clock.

The settled battle screen shows no wave counter, so after a move the operator cannot tell whether the enemy of the next move is the one that was read.
On 2026-12-15 (arena battle 5) a loop of clear-all moves ran two moves on a wave whose text was never read. `judge` compares the frame AFTER a move with the
state BEFORE it and says `wave_changed=yes|no|unsure`; `unsure` is the safe answer when a signal cannot decide (a missed change is the dangerous error).

Signals (all from the frame, nothing from the wall clock):
  bars     the enemy HP bars (enemy.hp_bars): their number, places (x0, x1) and fill. A bar of the after frame that has no bar at its place before = another line-up.
  picture  the enemy picture as a grid (enemy.ART_GRID): the share of cells that changed by more than enemy.CELL_LEVEL. Idle animation moves up to 0.135 of the cells
           (same enemy), a real defender change 0.296 to 0.418 (review 63); in between is `unsure`.
  refill   a bar that was damaged (below enemy.FRESH_PCT) and is back at full on the same place with the SAME picture is a second bar of the same enemy:
           `bar_changed=yes`, `wave_changed=no`. With another picture it is a new wave.
  counter  the chest and coin counter at the top left of a stage (it steps when an enemy dies; the arena shows the 戰力點 there, which does not step): a step
           with the bars and the picture unchanged is `unsure`.
  banner   the banner of the next defender or a loading screen (the caller passes it): never `no`.

`yes`   the bars show another line-up (a new bar, all full), or the same places with a clearly other picture and full bars.
`no`    the same bars and the same picture (the enemy may be damaged, a bar may be refilled), or fewer bars of which a survivor is damaged (one enemy killed).
`unsure` everything else: an unreadable bar before or after, a picture change between the two limits, fewer bars with every survivor full (a new wave with fewer
        enemies looks like this), a damaged enemy with another picture, a counter step, a banner.

The run folder keeps `wave-state.json` (the fingerprint of the last frame, `wave_seen` = the waves counted so far (starts at 1, +1 for each `yes`), `pending_read` =
the operator has to read the defender before the next move, `defender` = what the operator named last). `READ_DEFENDER` is pending after `yes` and after `unsure`; it
is cleared by `acknowledge` (a tool run with --defender NAME). Tools: status.py --run DIR, spin.sh (through spin_one.py), turn.py.
"""
import json
import os
import sys
import tempfile
from pathlib import Path

import cv2
import numpy as np

import enemy

STATE = 'wave-state.json'
COUNTER = (slice(100, 135), slice(0, 190))   # rows and columns of the chest and coin counter in the 540x1170 frame
COUNTER_LEVEL = 40       # max channel change of a counter pixel
COUNTER_SHARE = 0.02     # share of the counter pixels that changed: a digit stepped
GRID = enemy.ART_GRID


def fingerprint(frame):
    """The signals of one frame as plain data (JSON-safe): bars [[x0, x1, pct]], art (the picture grid, rows of three ints), counter (a small grayscale crop)."""
    small = enemy.small_frame(frame)
    art = cv2.resize(small[enemy.ART], GRID, interpolation=cv2.INTER_AREA)
    counter = cv2.resize(small[COUNTER], (48, 9), interpolation=cv2.INTER_AREA)
    return dict(bars=[list(b) for b in enemy.hp_bars(small)], art=art.astype(int).tolist(), counter=counter.astype(int).tolist())


class Verdict:
    def __init__(self, changed, reason, bar_changed=False, share=None):
        self.changed, self.reason, self.bar_changed, self.share = changed, reason, bar_changed, share

    def text(self):
        return f'wave_changed={self.changed}' + (' bar_changed=yes' if self.bar_changed else '')

    def __repr__(self):
        return f'Verdict({self.text()}, {self.reason!r}, share={self.share})'


def _share(a, b):
    return float((np.abs(np.array(a, float) - np.array(b, float)).max(axis=2) > enemy.CELL_LEVEL).mean())


def _counter_stepped(a, b):
    return float((np.abs(np.array(a, float) - np.array(b, float)) > COUNTER_LEVEL).mean()) > COUNTER_SHARE


def judge(before, after, banner=False):
    """Verdict of two fingerprints (BEFORE may be None: no state yet). See the module text for the rules."""
    if before is None:
        return Verdict('unsure', 'no state before this frame to compare with')
    old, now = before['bars'], after['bars']
    if not old or not now:
        return Verdict('unsure', 'an enemy HP bar is not readable ' + ('before' if not old else 'after') + ' the move (an effect over the bar, a banner or a dialog)')
    share = _share(before['art'], after['art'])
    unmatched = [b for b in now if not any(abs(b[0] - o[0]) <= enemy.EDGE_SHIFT and abs(b[1] - o[1]) <= enemy.EDGE_SHIFT for o in old)]
    full = all(b[2] >= enemy.FRESH_PCT for b in now)
    if unmatched:
        if full:
            return Verdict('yes', f'a bar at {unmatched[0][0]}..{unmatched[0][1]} has no bar before it and every bar is full: another line-up', share=share)
        return Verdict('unsure', 'a new bar place and a damaged bar: not a clear new wave', share=share)
    if len(now) < len(old):
        if any(b[2] < enemy.FRESH_PCT for b in now):
            return Verdict('no', 'one enemy less and a survivor is damaged: the same wave', share=share)
        return Verdict('unsure', 'fewer bars and every survivor is full: one enemy killed, or a new wave with fewer enemies', share=share)
    refilled = any(o[2] < enemy.FRESH_PCT and abs(o[0] - b[0]) <= enemy.EDGE_SHIFT and b[2] >= enemy.FRESH_PCT for o in old for b in now)
    if len(now) > len(old):
        return Verdict('unsure', 'more bars at the same places than before', share=share)
    if share >= enemy.NEW_SHARE:
        if full:
            return Verdict('yes', f'the same bar places, every bar full and another enemy picture (share {share:.2f})', share=share)
        return Verdict('unsure', f'the picture changed (share {share:.2f}) but a bar is damaged: an effect or a hit flash', share=share)
    if share <= enemy.SAME_SHARE:
        if _counter_stepped(before['counter'], after['counter']):
            return Verdict('unsure', 'the chest or coin counter stepped but the bars and the picture did not change', share=share)
        if banner:
            return Verdict('unsure', 'a banner or loading screen is on the frame', share=share)
        return Verdict('no', 'the same bars and the same picture' + (' (a bar is back at full: a second bar of the same enemy)' if refilled else ''), bar_changed=refilled, share=share)
    return Verdict('unsure', f'the picture changed by {share:.2f}, between the idle limit {enemy.SAME_SHARE} and the new limit {enemy.NEW_SHARE}', share=share)


def judge_frames(before, after, banner=False):
    return judge(fingerprint(before) if before is not None else None, fingerprint(after), banner)


# ---- the run state -----------------------------------------------------------------------------------------------------------------
def path_of(run_dir):
    return Path(run_dir) / STATE


def load_state(run_dir):
    try:
        data = json.loads(path_of(run_dir).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) and isinstance(data.get('wave_seen'), int) else None


def save_state(run_dir, state):
    path = path_of(run_dir)
    handle, name = tempfile.mkstemp(dir=str(path.parent), prefix='.wave-state-', suffix='.tmp')
    try:
        with os.fdopen(handle, 'w', encoding='utf-8') as out:
            json.dump(state, out, ensure_ascii=False)
        os.replace(name, path)
    except BaseException:
        try:
            os.unlink(name)
        except OSError:
            pass
        raise


def pending(run_dir):
    """The state when the operator still has to read the defender of this run (READ_DEFENDER), else None. A touch that was sent and whose frame was not judged yet
    (`touch_pending`: an exit 3, a status that failed) counts as pending too (review 90 round 1, High)."""
    state = load_state(run_dir)
    return state if state and (state.get('pending_read') or state.get('touch_pending')) else None


def mark_touch(run_dir):
    """A move is about to touch the phone (arena run). Until a frame after it is judged `no`, the next arena move is refused: after exit 3 (the outcome is uncertain, there is no
    STATUS line) the wave may have changed. A folder without a state gets one."""
    state = load_state(run_dir) or dict(wave_seen=1, pending_read=False, defender=None, fp=None, last='')
    state['touch_pending'] = True
    state['last'] = 'a move was sent and no frame after it was judged'
    save_state(run_dir, state)


def clear_touch(run_dir):
    """The move did not touch the phone (refused before the touch): nothing to judge."""
    state = load_state(run_dir)
    if state and state.get('touch_pending'):
        state['touch_pending'] = False
        save_state(run_dir, state)


def acknowledge(run_dir, name):
    """The operator read the defender and says which (`--defender NAME`): the next move may go on. No state yet: nothing to clear."""
    state = load_state(run_dir)
    if state is None:
        return
    state['pending_read'], state['touch_pending'], state['defender'] = False, False, name
    save_state(run_dir, state)


def update(run_dir, frame, before=None, banner=False):
    """Judge FRAME against BEFORE (a frame, the reference of the move) or, without it, against the state of the run folder; keep the new state.
    Returns (Verdict, state). A run folder with no state starts at wave_seen=1 with `unsure` (nothing to compare): the first frame of a run is no change."""
    state = load_state(run_dir)
    now = fingerprint(frame)
    old = fingerprint(before) if before is not None else (state or {}).get('fp')
    if state is None:
        state = dict(wave_seen=1, pending_read=False, defender=None, fp=None, last='')
        verdict = judge(old, now, banner) if old is not None else Verdict('no', 'first frame of this run: the wave is the first one (nothing to compare)')
    else:
        verdict = judge(old, now, banner)
    if verdict.changed == 'yes':
        state['wave_seen'] += 1
    if verdict.changed in ('yes', 'unsure'):
        state['pending_read'] = True
    state['touch_pending'] = False   # the frame after the move is judged now; only `no` leaves nothing pending
    state['fp'], state['last'] = now, verdict.text() + ' ' + verdict.reason
    save_state(run_dir, state)
    return verdict, state


def read_lines(verdict, state):
    """The lines that a tool prints after a move whose verdict is yes or unsure."""
    if verdict.changed == 'no':
        return []
    return [f'WAVE_CHANGED {verdict.text()} wave_seen={state["wave_seen"]}: {verdict.reason}',
            'READ_DEFENDER: another defender may be on the screen. Long-press the enemy (540,620), read its text, then say what it is in a step of its own: '
            '`status.py --capture --run RUN_DIR --defender NAME` (a name of defender_list.py list, or unlisted); turn.py: run again with --wave N --defender NAME. '
            'spin.sh refuses the next arena move until that step was made (a --defender on the move itself does not clear it).']


if __name__ == '__main__':
    import argparse
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('before', type=Path)
    p.add_argument('after', type=Path)
    a = p.parse_args()
    import screen
    sys.stdout.reconfigure(encoding='utf-8')
    print(repr(judge_frames(screen.read_frame(a.before), screen.read_frame(a.after))))
