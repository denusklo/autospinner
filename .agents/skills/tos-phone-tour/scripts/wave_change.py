"""Wave-change signal that does not need the wave number (work order 90, item 2). Reads frames only; no device, no input, no clock.

The settled battle screen shows no wave counter, so after a move the operator cannot tell whether the enemy of the next move is the one that was read.
On 2026-12-15 (arena battle 5) a loop of clear-all moves ran two moves on a wave whose text was never read. `judge` compares the frame AFTER a move with the
state BEFORE it and says `wave_changed=yes|no|unsure`; `unsure` is the safe answer when a signal cannot decide (a missed change is the dangerous error).

Signals (all from the frame, nothing from the wall clock):
  bars     the enemy HP bars: how many enemies, the place of each (x0, x1 of its lower bar: enemy.hp_bars) and EVERY bar of each (enemy.hp_stack, work order 126, issue #80: an enemy
           has one bar or two; the upper one is the active one; a bar that is not readable is `?`). A bar of the after frame that has no bar at its place before = another line-up.
  picture  the enemy picture as a grid (enemy.ART_GRID): the share of cells that changed by more than enemy.CELL_LEVEL. Idle animation moves up to 0.135 of the cells
           (same enemy), a real defender change 0.296 to 0.418 (review 63); in between is `unsure`.
  refill   the next bar of the SAME enemy: the active bar was damaged (below enemy.FRESH_PCT) and is back at full on the same place, or the upper bar of a two-bar enemy is gone, with
           the SAME picture: `bar_changed=yes`, `wave_changed=no`. With another picture it is a new wave. In the ARENA it is `unsure` (work order 118): no recorded defender has a second bar,
           and two equal defenders in a row look like this. LIMIT: when the first of two equal defenders is killed from a FULL bar, the two frames are the same and the answer is `no`.
  counter  the chest and coin counter at the top left of a stage (it steps when an enemy dies; the arena shows the 戰力點 there, which does not step): a step
           with the bars and the picture unchanged is `unsure`.
  banner   the banner of the next defender or a loading screen (the caller passes it): never `no`.

This is the ONE wave signal of the tools (work order 118, issue #30): `wave_changed=` of every STATUS line, the gate of spin.sh, and the next-defender check of turn.py read it from here.

`yes`   the bars show another line-up (a new bar), or the same places with a clearly other picture; and EVERY bar of the frame after is full and readable (work order 126: the upper
        bar of a two-bar enemy too. Before, only the lower bar counted, which is full all the time: a two-bar boss behind an effect was called a new wave on 25 recorded frame pairs).
`no`    the same bars and the same picture (the enemy may be damaged, a bar may be refilled), or fewer bars of which a survivor is damaged (one enemy killed). In the arena also: every
        bar readable (a bar that is full again is the only sign of a second defender of the same kind, and a bar that cannot be read cannot show it).
`unsure` everything else: no bar found before or after, a bar that is damaged or not readable where `yes` needs a full one, a picture change between the two limits, fewer bars with
        every survivor full (a new wave with fewer enemies looks like this), a counter step, a banner.

The HP bars have an answer of their own (work order 126; the rule of the owner for the phone app, issue #82: each HP bar is a sub-wave), `Verdict.sub_wave`, printed as `sub_wave=`:
`ended`   one enemy less; the upper bar of a two-bar enemy is gone; a bar is empty; a bar is full again.
`unknown` a bar that cannot be read on one of the two frames (a piece behind an effect is `?`, never a number and never `same`); bars at other places; a bar that rose; after a move
          also a bar that was full before and is full after (no damage, or a bar that ended in one move with a full one behind it: the two look the same).
`same`    every bar of the frame before is still there, readable, and none is higher. Not printed.
The tools do not stop on it (in the arena the next bar and an unreadable bar are `wave_changed=unsure`); the service of the phone app stops its automatic play on `ended` and `unknown`
(bridge/core.py reads this same Verdict).

The bar as a witness for the same enemy (work order 167, issue #146; `by_the_bar`). A new enemy and a new bar stand at 100 percent: 334 of the 334 recorded new enemies whose bar can be read on the
first picture that shows them. So a bar that is lower at its place after ONE move, not empty and SURELY below full, is the bar of the same enemy, also when the picture moved by a share between the
two limits or something moved behind the counter; and `full before and after` is only a bar that really reads full. This part of the rule needs two things that no tool gives: NEAR (the caller knows
that nothing but this one move, or nothing at all, lies between the two frames; a frame of a run folder can come after several moves by hand) and the `limits` of every bar in both fingerprints (how
far the fill goes at least and at most: bridge/bar_ends.py). Only the service of the phone app gives them, and never in the arena, so every answer of the tools is the one of before.

The state file is not the only witness (work order 126, issue #83): `capture_check` compares the planning capture of every arena move with the last judged frame of the run folder, so
that a wave that ended by a hand move stops the next tool move (drag.py sets the mark of `mark_touch` in a run folder that has a state). Its text says exactly what is compared, the rule for a
defender whose HP bar is found on neither frame (only a picture share of enemy.SAME_SHARE or less passes), and what the check does NOT see (another defender behind the same effect
with the same icon and nearly the same picture; a second equal defender; a stage; turn.py, which has no capture check).

The run folder keeps `wave-state.json` (the fingerprint of the last frame, `wave_seen` = the waves counted so far (starts at 1, +1 for each `yes`), `pending_read` =
the operator has to read the defender before the next move, `defender` = what the operator named last, None = nothing was read in this battle). `READ_DEFENDER` is pending after `yes` and after `unsure`,
after a touch whose frame was not judged, and from the start of a battle until the FIRST read (work order 118: `unread`; the default in the arena, which `arena_seen` sees on the frame). Only the read step
clears it: `status.py --capture --run DIR --defender NAME` on the settled battle screen (`acknowledge`). A --defender on a move of spin.sh never clears it; turn.py takes the name for the first wave of its
own run and stops at the next change. Tools: status.py --run DIR, spin.sh (through spin_one.py), turn.py.
"""
import json
import os
import sys
import tempfile
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

import enemy

STATE = 'wave-state.json'
COUNTER = (slice(100, 135), slice(0, 190))   # rows and columns of the chest and coin counter in the 540x1170 frame
# Work order 167: how far two readings of ONE bar can lie apart, in columns of the 540x1170 frame. Measured on 2,695 recorded pairs of captures of one untouched screen: 0 columns on 431 of the 432 bars below
# full that both captures show (2 columns on the last one, a bar at 0 percent), and 2,513 bars are full on both. With 1 as the margin a bar is lower when it lost 2 columns or more: 0.6 percent of a wide bar,
# 2.4 percent of a narrow one.
READ_COLUMNS = 1
ROSE = 'an enemy HP bar rose'   # the reason of the HP-bar answer `unknown` for a bar that is higher and not full
COUNTER_LEVEL = 40       # max channel change of a counter pixel
COUNTER_SHARE = 0.02     # share of the counter pixels that changed: a digit stepped
GRID = enemy.ART_GRID
# Work order 118: the mark of the arena, the gold arms of the 戰力點 at the top left (the number beside it is not in the picture and not compared). A stage shows a chest there, a preview a banner. The hall behind
# it does not move: on 22,778 recorded frames (battles, menus, dialogs) the share of equal pixels is 0.93 to 1.00 in the arena and at most 0.52 elsewhere (a dimmed arena screen under a dialog is `elsewhere`).
ARENA_MARK = Path(__file__).resolve().parent / 'fixtures' / 'wo118' / 'arena-mark.png'
ARENA_AT = (slice(104, 130), slice(4, 32))   # 540x1170 frame
ARENA_LEVEL, ARENA_SHARE = 24, 0.75


def fingerprint(frame):
    """The signals of one frame as plain data (JSON-safe): bars [[x0, x1, pct]] (the lower bar of each enemy: its place), stack [[lower, upper]] for the same enemies (work order 126: every
    bar; enemy.hp_stack: a percentage, '?' for a bar that is not readable, upper None for an enemy with one bar), art (the picture grid, rows of three ints), counter (a small grayscale crop)."""
    small = enemy.small_frame(frame)
    art = cv2.resize(small[enemy.ART], GRID, interpolation=cv2.INTER_AREA)
    counter = cv2.resize(small[COUNTER], (48, 9), interpolation=cv2.INTER_AREA)
    bars, stack = enemy.hp_bars(small), enemy.hp_stack(small)
    return dict(bars=[list(b) for b in bars], stack=[[lower, upper] for _, _, lower, upper in stack], art=art.astype(int).tolist(), counter=counter.astype(int).tolist())


@lru_cache(maxsize=1)
def _arena_mark():
    picture = cv2.imread(str(ARENA_MARK))
    if picture is None:
        raise ValueError(f'The picture {ARENA_MARK.name} is missing or unreadable.')
    return picture.astype(np.int16)


def arena_seen(frame):
    """True when FRAME (540x1170 or 1080x2340) shows the mark of an arena battle."""
    small = enemy.small_frame(frame)
    return float((np.abs(small[ARENA_AT].astype(np.int16) - _arena_mark()).max(axis=2) <= ARENA_LEVEL).mean()) >= ARENA_SHARE


class Verdict:
    """CODE names the rule that gave the answer (a caller that needs more than yes, no and unsure reads it, never the text). SUB_WAVE (work order 126): the answer of the HP bars, `same`,
    `ended` or `unknown` (sub_wave), None when no two frames were compared; SUB_REASON says why. PROOF (work order 167): the words of `by_the_bar` that say why the bars are those of the same enemy, or ''.
    BY_BAR: the wave or the HP-bar answer is `same` only because of that function."""
    def __init__(self, changed, reason, bar_changed=False, share=None, code='', sub_wave=None, sub_reason='', proof='', by_bar=False):
        self.changed, self.reason, self.bar_changed, self.share, self.code, self.sub_wave, self.sub_reason = changed, reason, bar_changed, share, code, sub_wave, sub_reason
        self.proof, self.by_bar, self.held = proof, by_bar, False   # HELD: the bars prove it, and only the counts could not be read (a book flies behind them): another capture can show them

    def text(self):
        """`wave_changed=..`, then `bar_changed=yes` (the next bar of the same enemy) and `sub_wave=ended|unknown` when they are so. A new wave says nothing about the bars of the old one."""
        return (f'wave_changed={self.changed}' + (' bar_changed=yes' if self.bar_changed else '')
                + (f' sub_wave={self.sub_wave}' if self.sub_wave in ('ended', 'unknown') and self.changed != 'yes' else ''))

    def __repr__(self):
        return f'Verdict({self.text()}, {self.reason!r}, share={self.share}, sub_wave={self.sub_wave}: {self.sub_reason!r})'


def _share(a, b):
    return float((np.abs(np.array(a, float) - np.array(b, float)).max(axis=2) > enemy.CELL_LEVEL).mean())


def _counter_stepped(a, b):
    return float((np.abs(np.array(a, float) - np.array(b, float)) > COUNTER_LEVEL).mean()) > COUNTER_SHARE


def stack_of(fp):
    """[(x0, x1, lower, upper)] of a fingerprint: every bar of every enemy (enemy.hp_stack). A fingerprint that was saved before work order 126 has no `stack`: each of its bars counts as
    the one readable bar of its enemy, which is what the signal assumed then."""
    stack = fp.get('stack')
    if stack is None or len(stack) != len(fp['bars']):
        stack = [[b[2], None] for b in fp['bars']]
    return [(b[0], b[1], s[0], s[1]) for b, s in zip(fp['bars'], stack)]


def readable(stack):
    """True when there is a bar and no bar is `?`."""
    return bool(stack) and all('?' not in (lower, upper) for _, _, lower, upper in stack)


def _same_place(a, b):
    return abs(a[0] - b[0]) <= enemy.EDGE_SHIFT and abs(a[1] - b[1]) <= enemy.EDGE_SHIFT


def next_bar(old, now):
    """What says that a bar of the SAME enemy took the place of the one before: `upper` (the upper bar of a two-bar enemy is gone), `refill` (the active bar was damaged and is full
    again), or '' (nothing does). Only bars at the same place count, and for `refill` only readable ones."""
    for a in now:
        for b in old:
            if not _same_place(a, b):
                continue
            if b[3] is not None and a[3] is None:
                return 'upper'
            was, is_ = enemy.active(b[2], b[3]), enemy.active(a[2], a[3])
            if '?' not in (was, is_) and was < enemy.FRESH_PCT <= is_:
                return 'refill'
    return ''


def sub_wave(old, now, moved=True):
    """Work order 126 (issue #80; the rule of the owner for the app, issue #82): the answer of the HP bars of two frames, ('same' | 'ended' | 'unknown', reason). Each HP bar is a sub-wave.
    OLD, NOW: stack_of(fingerprint). `same` only when every bar of OLD is still there, readable, and did not rise.

    ended    one enemy less; the upper bar of a two-bar enemy is gone; a bar is empty; a bar is full again
    unknown  a bar that cannot be read on one of the frames (a piece behind an effect: enemy.hp_stack says `?`), bars at other places, a second bar above a bar that had none, a lower
             bar that fell while the upper one is there, a bar that rose without being full. After a move (MOVED) also a bar that was full before and is full after: no damage, or a bar
             that ended in one move with a full one behind it, look the same."""
    if not readable(old) or not readable(now):
        return 'unknown', 'an enemy HP bar cannot be read ' + ('before' if not readable(old) else 'after') + (' the move' if moved else ' (the later frame)' if readable(old) else ' (the earlier frame)')
    if len(now) < len(old):
        return 'ended', 'one enemy HP bar less than before'
    if len(now) > len(old) or any(not _same_place(a, b) for a, b in zip(now, old)):
        return 'unknown', 'the enemy HP bars are at other places than before'
    for a, b in zip(now, old):
        if b[3] is not None and a[3] is None:
            return 'ended', 'the upper bar of a two-bar enemy is gone'
        if b[3] is None and a[3] is not None:
            return 'unknown', 'a second bar is above the bar that was read before'
        was, is_ = enemy.active(b[2], b[3]), enemy.active(a[2], a[3])
        if b[3] is not None and a[2] < b[2] - 1:
            return 'unknown', 'the lower bar fell while the upper one is there'
        if is_ == 0:
            return 'ended', 'an enemy HP bar is empty'
        if is_ > was + 1:
            return ('ended', 'an enemy HP bar is full again') if is_ >= enemy.FRESH_PCT else ('unknown', ROSE)
        if moved and was >= enemy.FRESH_PCT and is_ >= enemy.FRESH_PCT:
            return 'unknown', 'an enemy HP bar was full before and after the move: no damage, or the next bar'
    return 'same', 'the same bars, none higher than before'


def show_bar(value, limits, width):
    """The active bar of an enemy as text: its number (`91%`), else what its limits say (`58-66%`), else `?`. A bar that is surely below full never shows `100%` (333 of 334 columns is 99.7 percent)."""
    if value == 100 and limits is not None and limits[1] < width:
        return '99%'
    if value != '?' or limits is None:
        return '?' if value == '?' else f'{value}%'
    return f'{min(100, 100 * limits[0] // width)}-{min(100, -(-100 * limits[1] // width))}%'


def by_the_bar(before, after, moved, sub, why):
    """Work order 167: what the bars prove when the two frames are NEAR (module text). SUB, WHY: the answer of `sub_wave`. Returns (sub, why, damaged, proof): the HP-bar answer, now with the limits of the
    bars; DAMAGED, a bar is surely below full; PROOF, the words that say why this is the same enemy, or ''.

    The proof needs every enemy at its place with its number of bars, the limits of every active bar on both frames, no bar that is empty and none that can be higher than before. `At its place` is stricter
    here than _same_place: both ends within enemy.CAP_SHIFT (2) columns. The bar of one enemy had its ends within 1 column on all 285 recorded stage moves; of the 68 new enemies that _same_place takes for
    the old one, 20 were 3 columns or more beside it. Then one bar that is SURELY below full is enough, because the bars of a new wave are all full: after a move it must also be surely LOWER than before
    (READ_COLUMNS), and between two captures without a move it must stand where it stood.
    HP bar `same`: every bar is surely below full, so none of them is a new one. A bar that was surely below full and is full now is `ended`: full again (99 to 100 percent too: a kill in one move of an
    enemy that had lost a little; recorded one time, 2026-12-26: the next battle with the same enemy)."""
    old, now, was, is_ = stack_of(before), stack_of(after), before.get('limits'), after.get('limits')
    if sub == 'ended' or not was or not is_ or not len(old) == len(now) == len(was) == len(is_) or None in was or None in is_:
        return sub, why, False, ''
    fell, below, rose, unclear = [], [], False, False
    for a, b, new, gone in zip(now, old, is_, was):
        if max(abs(a[0] - b[0]), abs(a[1] - b[1])) > enemy.CAP_SHIFT or (a[3] is None) != (b[3] is None) or (a[3] is not None and ('?' in (a[2], b[2]) or a[2] < b[2] - 1)):
            return sub, why, False, ''   # another place, one bar more or less, a lower bar that fell while the upper one is there
        width, wide, one, two = b[1] - b[0], a[1] - a[0], enemy.active(*b[2:]), enemy.active(*a[2:])
        first, last = (b[0] + gone[0], b[0] + gone[1]), (a[0] + new[0], a[0] + new[1])   # columns of the frame: the place of an end of the bar differs by a column or two between two readers
        numbers, higher = '?' not in (one, two), last[0] > first[1] + READ_COLUMNS
        if new[0] == 0 or two == 0 or (numbers and two > one + 1):
            return sub, why, False, ''   # empty, or higher: `sub_wave` has said it
        if higher and new[0] >= wide - READ_COLUMNS and gone[1] < width:
            return 'ended', 'an enemy HP bar is full again', False, ''
        rose = rose or higher
        unclear = unclear or not (numbers or not moved or last[1] <= first[0] + READ_COLUMNS)   # a bar without a number after a move: its limits must say that it is not higher
        below.append(new[1] < wide)
        if below[-1] and last[1] < first[0] - READ_COLUMNS:
            fell.append(f'{show_bar(one, gone, width)} to {show_bar(two, new, wide)}')
    if rose and sub == 'unknown':
        why = ROSE
    if rose or unclear:
        return sub, why, any(below), ''
    if all(below) and sub == 'unknown':
        sub, why = 'same', 'the same bars, none higher than before, and each one is below full'
    proof = (f'a bar is lower at its place ({", ".join(fell)})' if moved and fell else 'a bar below full stands where it stood' if not moved and any(below) and not fell else '')
    return sub, why, any(below), proof


def bars_rest(first, now):
    """True when every bar of two fingerprints with `limits` stands at the same place and at the same height (READ_COLUMNS). False also when a bar is not known on one of the two."""
    one, two = first.get('limits'), now.get('limits')
    if not one or not two or len(one) != len(two) or None in one or None in two:
        return False
    return all(max(abs(a[0] - b[0]), abs(a[1] - b[1])) <= enemy.CAP_SHIFT and max(a[0] + u[0], b[0] + v[0]) - min(a[0] + u[1], b[0] + v[1]) <= READ_COLUMNS
               for a, b, u, v in zip(first['bars'], now['bars'], one, two))


def surely_damaged(fp):
    """True when a bar of the fingerprint FP has limits that end before its right end: it is not the bar of a new enemy."""
    return any(limits is not None and limits[1] < bar[1] - bar[0] for bar, limits in zip(fp['bars'], fp.get('limits') or ()))


def judge(before, after, banner=False, arena=False, moved=True, near=False, digits=None):
    """Verdict of two fingerprints (BEFORE may be None: no state yet). ARENA: an arena battle (the next bar of the same enemy is `unsure`, and `no` needs readable bars). MOVED: a move
    was sent between the two frames; False for two captures of a screen that no tool touched (the planning capture against the last judged frame). See the module text for the rules.
    NEAR (work order 167): the caller knows that nothing but this one move (MOVED) or nothing at all lies between the two frames: then the bars are a witness for the same enemy (`by_the_bar`;
    no tool says it, and it counts for nothing in the arena). DIGITS: what the caller read of the two counts, True: the same digits, False: another one, None: not read. It only takes that witness
    away: a count that really stepped (an enemy died), or a change at the counter that nobody could read."""
    if before is None:
        return Verdict('unsure', 'no state before this frame to compare with', code='no_state')
    old, now = stack_of(before), stack_of(after)
    said = sub, sub_why = sub_wave(old, now, moved)
    share, stepped = _share(before['art'], after['art']), _counter_stepped(before['counter'], after['counter'])
    below, proof, held = False, '', False
    if near and not arena:
        sub, sub_why, below, proof = by_the_bar(before, after, moved, sub, sub_why)
        if digits is False or (stepped and not digits):   # an enemy died, or nobody can say that none did: the bars are no witness. What they say against the same enemy stays
            held, proof = bool(proof) and digits is None, ''
            sub, sub_why = said if sub == 'same' else (sub, sub_why)

    def verdict(changed, reason, code, bar_changed=False, by_bar=False):
        out = Verdict(changed, reason, bar_changed, share, code, sub, sub_why, proof, by_bar or (sub, said[0]) == ('same', 'unknown'))
        out.held = held and changed == 'unsure'
        return out
    if not old or not now:
        return verdict('unsure', 'an enemy HP bar is not readable ' + ('before' if not old else 'after') + (' the move' if moved else '') + ' (an effect over the bar, a banner or a dialog)', 'bars')
    unmatched = [b for b in now if not any(_same_place(b, o) for o in old)]
    values = [v for _, _, lower, upper in now for v in ((lower,) if upper is None else (lower, upper))]   # EVERY bar of the frame after: the upper bar of a two-bar enemy too (issue #80)
    damaged = below or any(v != '?' and v < enemy.FRESH_PCT for v in values)
    hidden = any(v == '?' for v in values)
    full = not damaged and not hidden
    not_full = 'a bar is damaged' if damaged else 'a bar cannot be read (`?`)'
    if unmatched:
        if full:
            return verdict('yes', f'a bar at {unmatched[0][0]}..{unmatched[0][1]} has no bar before it and every bar is full: another line-up', 'place')
        return verdict('unsure', 'a new bar place and ' + ('a damaged bar' if damaged else not_full) + ': not a clear new wave', 'place')
    if len(now) < len(old):
        if damaged:
            return verdict('no', 'one enemy less and a survivor is damaged: the same wave', 'fewer')
        return verdict('unsure', 'fewer bars and ' + ('every survivor is full' if full else 'a survivor cannot be read') + ': one enemy killed, or a new wave with fewer enemies', 'fewer')
    followed = next_bar(old, now)
    if len(now) > len(old):
        return verdict('unsure', 'more bars at the same places than before', 'more')
    if share >= enemy.NEW_SHARE:
        if full:
            return verdict('yes', f'the same bar places, every bar full and another enemy picture (share {share:.2f})', 'picture')
        if damaged:
            return verdict('unsure', f'the picture changed (share {share:.2f}) but a bar is damaged: an effect or a hit flash', 'picture')
        return verdict('unsure', f'the picture changed (share {share:.2f}) and {not_full}: not a clear new wave', 'picture')
    if banner and proof:
        proof = ''
    if proof and (stepped or share > enemy.SAME_SHARE):   # work order 167: without the bars this is `counter` or `between`
        moves = [f'the picture moved by {share:.2f}'] * (share > enemy.SAME_SHARE) + ['something moved behind the counter, its digits are the same'] * stepped
        return verdict('no', f'{proof}: the same enemy, a new one has a full bar ({", ".join(moves)})', 'bar', by_bar=True)
    if share <= enemy.SAME_SHARE:
        if stepped:
            return verdict('unsure', 'the chest or coin counter stepped but the bars and the picture did not change', 'counter')
        if banner:
            return verdict('unsure', 'a banner or loading screen is on the frame', 'banner')
        if followed and arena:
            return verdict('unsure', ('a damaged bar is back at full with the same picture: in the arena this is another defender of the same kind, or an enemy that healed' if followed == 'refill' else
                                      'the upper bar of a two-bar enemy is gone with the same picture: the next bar of this defender, whose text was not read for it'), 'refill', True)
        if arena:
            # In the arena a bar that is full again is the ONLY sign of a second defender of the same kind: a bar that is not readable cannot show it. After a move every bar of both frames
            # must be readable; between two captures of a still screen a bar may be hidden on both (it was hidden when the frame before was judged), not on one of them.
            marks = lambda stack: [(lower == '?', upper == '?') for _, _, lower, upper in stack]   # noqa: E731
            if (moved and not (readable(old) and readable(now))) or (not moved and marks(old) != marks(now)):
                return verdict('unsure', 'the same picture, but an enemy HP bar cannot be read (`?`): in the arena a bar that is full again is the only sign of another defender of the same kind', 'unread')
        return verdict('no', 'the same bars and the same picture' + (' (a bar is back at full: a second bar of the same enemy)' if followed == 'refill' else
                                                                      ' (the upper bar is gone: the next bar of the same enemy)' if followed else ''), 'same', bool(followed))
    return verdict('unsure', f'the picture changed by {share:.2f}, between the idle limit {enemy.SAME_SHARE} and the new limit {enemy.NEW_SHARE}', 'between')


def judge_frames(before, after, banner=False, arena=False, moved=True):
    return judge(fingerprint(before) if before is not None else None, fingerprint(after), banner, arena, moved)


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


def new_state():
    """The state of a battle whose first wave nobody has read yet."""
    return dict(wave_seen=1, pending_read=False, defender=None, fp=None, last='')


def unread(run_dir):
    """Work order 118 (issue #39; owner decision 14): why the next ARENA move needs a read of the defender first, or None. The first wave of a battle counts as unread: no state in the folder, a
    battle that ended (the result screen), or a state in which no defender was named."""
    state = load_state(run_dir)
    if state is None:
        return 'the first wave of this battle was not read (no read is recorded in this run folder)'
    if state.get('ended'):
        return 'the battle before ended on its result screen: the first wave of the next battle was not read'
    if state.get('pending_read') or state.get('touch_pending'):
        return f'the move before ended with: {state.get("last", "")}'
    if not state.get('defender'):
        return 'the first wave of this battle was not read (no defender was named in this run folder)'
    return None


def pending(run_dir):
    """The state when the operator still has to read the defender of this run (READ_DEFENDER), else None. A touch that was sent and whose frame was not judged yet
    (`touch_pending`: an exit 3, a status that failed) counts as pending too (review 90 round 1, High)."""
    state = load_state(run_dir)
    return state if state and (state.get('pending_read') or state.get('touch_pending')) else None


def mark_touch(run_dir):
    """A move is about to touch the phone (an arena move of spin.sh or turn.py; any move of drag.py in a folder with a state). Until a frame after it is judged `no`, the next arena move is refused: after exit 3 (the outcome is uncertain, there is no
    STATUS line) the wave may have changed. A folder without a state gets one."""
    state = load_state(run_dir) or new_state()
    state['touch_pending'] = True
    state['last'] = 'a move was sent and no frame after it was judged'
    save_state(run_dir, state)


def clear_touch(run_dir):
    """The move did not touch the phone (refused before the touch): nothing to judge."""
    state = load_state(run_dir)
    if state and state.get('touch_pending'):
        state['touch_pending'] = False
        save_state(run_dir, state)


def undo_touch(run_dir, before):
    """The move of turn.py or drag.py was refused before the touch: the state is again what it was (BEFORE: load_state before mark_touch, None = there was none: still an unread battle)."""
    save_state(run_dir, before or new_state())


def battle_over(run_dir):
    """The result screen: nothing is pending any more, and the next battle of this folder starts with an unread first wave. A folder without a state needs no note."""
    state = load_state(run_dir)
    if state is not None:
        save_state(run_dir, dict(new_state(), wave_seen=state['wave_seen'], ended=True, last='the result screen: the battle is over'))


def acknowledge(run_dir, name):
    """The operator read the defender and says which (`--defender NAME`): the next move may go on. No state yet: nothing to clear."""
    state = load_state(run_dir)
    if state is None:
        return
    state['pending_read'], state['touch_pending'], state['defender'] = False, False, name
    save_state(run_dir, state)


def mark_read(run_dir, name):
    """The read step without a frame, for offline replays and tests of the MOVE in a folder of their own: a state in which the first wave was read as NAME. No tool of the operator calls it."""
    save_state(run_dir, dict(new_state(), defender=name, last='read without a frame (offline replay)'))


def icon_of(frame):
    """The label of the skill icon beside the enemy (defender.read: `five_colour`, `convert+first_no:l@slot2`, `none`, `unknown` ...), or None when the frame cannot be read."""
    try:
        import defender
        return defender.read(frame).label
    except Exception:   # noqa: BLE001  (a witness that is missing is no witness: the callers treat None as `unknown`)
        return None


def icon_known(label):
    """True for a label that names what was seen: not None, not `unknown` (an icon behind an effect or a number, a look-alike, no CD label)."""
    return bool(label) and not label.startswith('unknown') and label != '?'


def update(run_dir, frame, before=None, banner=False, arena=False, moved=None, icon=None):
    """Judge FRAME against BEFORE (a frame, the reference of the move) or, without it, against the state of the run folder; keep the new state. MOVED False: the caller knows that no move
    was played between BEFORE and FRAME (the board did not change: a dry run); None: decided here. ICON: the label of the skill icon on FRAME when the caller has read it (else it is
    read here); it is kept beside the fingerprint for capture_check.
    Returns (Verdict, state). A run folder with no state starts at wave_seen=1 with `unsure` (nothing to compare): the first frame of a run is no change."""
    state = load_state(run_dir)
    if state and state.get('ended'):
        state = None   # work order 118: the first frame of the next battle: a new count, nothing read
    now = fingerprint(frame)
    old = fingerprint(before) if before is not None else (state or {}).get('fp')
    # BEFORE is the reference of a move. Without it the frame is compared with the last judged frame: a move lies between the two only when a touch is open (exit 3, a status that failed)
    if moved is None:
        moved = before is not None or bool(state and state.get('touch_pending'))
    if state is None:
        state = new_state()
        verdict = judge(old, now, banner, arena, moved) if old is not None else Verdict('no', 'first frame of this run: the wave is the first one (nothing to compare)', code='first')
    else:
        verdict = judge(old, now, banner, arena, moved)
    if verdict.changed == 'yes':
        state['wave_seen'] += 1
    if verdict.changed in ('yes', 'unsure'):
        state['pending_read'] = True
    state['touch_pending'] = False   # the frame after the move is judged now; only `no` leaves nothing pending
    state['fp'], state['last'] = now, verdict.text() + ' ' + verdict.reason
    state['icon'] = icon if icon is not None else icon_of(frame)
    save_state(run_dir, state)
    return verdict, state


def capture_check(run_dir, frame, arena=True):
    """Work order 126 (issue #83): the planning capture of a move against the LAST JUDGED FRAME of the run folder (`fp` and `icon` of wave-state.json: the frame after the last move that
    status.py judged, or the frame of the last read step). Returns None (the same enemy: go on) or the text of the stop.

    Why: the state file knows only the moves of spin.sh, turn.py and (since 2026-12-27) drag.py. A wave that was ended in another way (a hand move) leaves no mark in it, and the next
    tool move on the NEXT defender passed without a read (11 of 92 recorded wave changes). What is compared, exactly:
      bars     the enemy HP bars: how many enemies, the place of each, EVERY bar of each (enemy.hp_stack); `judge` with MOVED false (no tool sent a move between the two frames)
      picture  the enemy area (rows 150 to 440 of the 540x1170 frame) as a grid of 27x14 cells: the share of cells that changed
      counter  the chest and coin counter at the top left (a stage; in the arena the place shows the points, which do not step)
      icon     the label of the skill icon beside the enemy (defender.read: under the `CD` label, the second icon, the side marks)
    NOT compared: the wave counter (`Battle n/m` is a banner at the start of a wave, not on a settled screen), the board, the team.
    The move goes on only when
      * `judge` says `no` (the same bars, the same picture) and the two icon labels are not both known and different; or
      * the bars are FOUND on both frames and agree, the HP-bar answer is `same` (review 126: every bar readable and none higher; a bar that is full again stops here too), the picture
        changed by a share BETWEEN the two limits (enemy.SAME_SHARE, enemy.NEW_SHARE) and the two icon labels are known and equal. Measured on the recorded arena captures of ONE still
        screen (the planning capture and the capture before the touch of the same move, 223 pairs): the same defender moves up to 0.257 of the cells (plates that turn round it, a
        glow). By the bars and the picture alone 12 of the 223 are not `no`: 7 between the limits with bars (all 7 go on: the icon is known and equal, the HP-bar answer is `same`),
        4 with no bar found (0.16 to 0.25), 1 at 0.257. The icon label is equal on 223 of 223 (known on 173, unknown on both on 50). On the recorded changes of the defender inside
        one battle the share is 0.27 and more, and the two labels are never known and equal (both known on 50, different on all 50). The margin between 0.257 and 0.27 is thin: that
        is why a share of NEW_SHARE and more always stops, with any icon.
      * A defender whose bars are found on NEITHER frame (a translucent shield or ring over the bar, a glow: 38 of the 223 still pairs; review 126 counted 82 of the 415 recorded
        arena planning captures) has the picture and the icon as its only witnesses: `judge` says `unsure` for it and the read step cannot change that, so without a rule every
        capture of such a defender would stop with no way on. The STRICT rule (review 126, the commander's decision): it goes on only with a share of SAME_SHARE or less and no two known, different icons.
        Between the limits it stops, also with a known and equal icon: two different defenders behind the same shield effect have the same icon and differ by 0.238 of the picture
        (sat-1212/b2 wave 2 against sat-1212/b5 wave 3: that pair passed before). Cost: of the 38 no-bar still pairs 34 go on and 4 stop (before: 36 and 2). Only here; every other
        caller of `judge` keeps `unsure`.
    Everything else stops: `yes`, a share of NEW_SHARE and more, a bar that is full again, another place, a bar that is readable on one frame only, an unknown icon between the limits,
    no bar on either frame with a share above SAME_SHARE.
    NOT seen (the limits of this check): another defender behind the same effect with the same icon whose picture differs by SAME_SHARE or less from the last judged frame (no bar is
    found, so nothing else can speak); a second defender that looks the same with the same bars; anything in a stage (no wave gate there); a kill outside the tools when the folder
    has no judged frame; turn.py (it has no capture check: a new turn.py run trusts its typed --wave and --defender).
    Nothing is written: a stop that came from an effect over the enemy is gone with the next capture, and a real change stops every capture until the read step
    (status.py --capture --run DIR --defender NAME) makes its frame the last judged one. A folder without a judged frame (no state, or a read without a frame: mark_read) has nothing to
    compare: `unread` decides there."""
    state = load_state(run_dir)
    if state is None or state.get('ended') or state.get('fp') is None:
        return None
    seen = fingerprint(frame)
    verdict = judge(state['fp'], seen, arena=arena, moved=False)
    # Review 126 (Low): `judge` gives the code `between` before it looks at the bars, so a bar that was damaged and is full again came here too. The HP-bar answer (no move between the
    # two frames) must be `same`: every bar readable on both frames and none higher.
    same, between = verdict.changed == 'no', verdict.changed == 'unsure' and verdict.code == 'between' and verdict.sub_wave == 'same'
    no_bar = verdict.code == 'bars' and not state['fp']['bars'] and not seen['bars']
    stepped = no_bar and _counter_stepped(state['fp']['counter'], seen['counter'])   # a stage counter that stepped: an enemy died (the arena shows its points there, which do not step)
    if no_bar and not stepped:
        # No bar was found when the frame before was judged (or read by the operator), and none is found now (a translucent shield or ring over the bar, a glow: arena-1215/b5 wave 3,
        # b7 wave 4). `judge` says `unsure` for that, and the read step cannot change it: without this rule every capture of such a defender would stop and no step would open it.
        # Only the picture and the icon can speak here. Review 126 (Medium), the strict rule: only a share of SAME_SHARE or less is the same defender; between the limits an equal
        # icon is NOT enough (two defenders behind the same shield have the same icon: sat-1212/b2 wave 2 and sat-1212/b5 wave 3, share 0.238).
        same, between = verdict.share <= enemy.SAME_SHARE, False
    was, now = state.get('icon'), icon_of(frame)
    both = icon_known(was) and icon_known(now)
    if same:
        if both and was != now:
            return f'the planning capture shows another skill icon beside the enemy (`{now}`) than the last judged frame of this run folder (`{was}`), with the same bars and the same picture'
        return None
    if between and both and was == now:
        return None   # the same defender behind an animation: the icon is the second witness
    extra = ('no HP bar is found on either frame and the counter at the top left stepped; ' if stepped else
             f'no HP bar is found on either frame, so only a picture share of {enemy.SAME_SHARE} or less passes as the same enemy; ' if no_bar else
             f'HP bar {verdict.sub_wave}: {verdict.sub_reason}; ' if verdict.code == 'between' and verdict.sub_wave != 'same' else '')
    return (f'the planning capture does not show the enemy of the last judged frame of this run folder ({verdict.text()}: {verdict.reason}; {extra}'
            f'picture share {verdict.share:.3f}; skill icon `{now or "?"}`, before `{was or "?"}`)')


def capture_line(why):
    """The READ_DEFENDER line of a capture_check stop."""
    return (f'READ_DEFENDER: {why}. A wave that ended by a hand move leaves no mark in the run folder: this capture is the only witness. '
            'Look at the screen. Another defender: long-press the enemy (540,620), read its text, close the dialog, then `status.py --capture --run RUN_DIR --defender NAME` '
            '(a name of defender_list.py list, or unlisted). The same defender behind an effect: run the move again with a new name (nothing was sent, a new capture is judged), '
            'or make the read step (its frame becomes the last judged one). '
            'spin.sh refuses the move until the capture shows the enemy of the last judged frame.')


def read_lines(verdict, state):
    """The lines that a tool prints after a move whose verdict is yes or unsure."""
    if verdict.changed == 'no':
        return []
    return [f'WAVE_CHANGED {verdict.text()} wave_seen={state["wave_seen"]}: {verdict.reason}', unread_line('another defender may be on the screen')]


def unread_line(why):
    """The READ_DEFENDER line: WHY, then the way on."""
    return (f'READ_DEFENDER: {why}. Long-press the enemy (540,620), read its text, close the dialog, then say what it is in a step of its own: '
            '`status.py --capture --run RUN_DIR --defender NAME` (a name of defender_list.py list, or unlisted); turn.py: run again with --wave N --defender NAME. '
            'spin.sh refuses the next arena move until that step was made (a --defender on the move itself does not clear it).')


if __name__ == '__main__':
    import argparse
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('before', type=Path)
    p.add_argument('after', type=Path)
    a = p.parse_args()
    import screen
    sys.stdout.reconfigure(encoding='utf-8')
    print(repr(judge_frames(screen.read_frame(a.before), screen.read_frame(a.after))))
