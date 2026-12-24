"""Work order 130 (issue #82): the wave answer of the service, and when another capture can help.

The rule is the one of the tools (wave_change.judge: one signal for the tools and the service, work order 126). It gets the HP bars as the service reads them (bar_ends.py: a bar behind a shield ring is
read from its two ends; in the arena only what the tools read). On the recorded moves of one wave the rule still says `unsure` for reasons that are no enemy. For three of them the service has a better
READING of the same two frames. None of them decides about a bar: the HP-bar answer of the rule must be `same`.

  counter    the rule says that the chest or coin counter stepped, but its digits are the same (counter.py): only the scene behind the numbers moved. The rule is asked again without that difference.
  coins      the enemy picture moved (plates that turn, clouds, a glow, a hit effect), every HP bar is readable, at its place and not higher, and the digits of BOTH counters are the same. In a stage
             each killed enemy steps the coin count, so no enemy died: the same wave. The proof does not use the count: on 160 recorded moves the tools say `another wave` from the bars and the picture alone.
             The count had stepped on 146 of them, and on the other 14 the pictures show the same enemy (its upper bar ended, or an effect). On 103 moves bars and picture say `same`: it had stepped on none.
             The count alone is not enough: on 9 of the changes the first capture still had the old one (the coins fly for a moment), and a bar that ends does not step it. That is why every HP bar must say
             `same` too: a new enemy has a full bar, and a full bar never passes here after a move.
             Not in the arena and not in a practice stage (they have no such count), and not when the skill icon beside the enemy is known on both frames and another one.
  icon       two captures with no move between them (the planning frame and the live frame), the picture moved by a share BETWEEN the two limits, every bar the same, and the skill icon is known and
             equal: the second witness of wave_change.capture_check, with its rule (work order 126).

A move that killed an enemy, a bar that ended, a bar that cannot be read and a bar that was full before and after a move are never `same` here: the HP-bar answer is the one of the rule.
And the readings take nothing away from the tools: where these say `another wave`, the service either has a proof of the same wave (on 37 recorded pairs of frames: a piece of a bar, or a moving picture
with the same coins), or it says so too. It never turns their `yes` into `unsure`, because only `yes` holds the next plan until the wave step (judge_frames).

`again` names what another capture of the same screen can clear. It decides only if the service ASKS for one; that capture is judged from zero, by the same rule.
"""
import bar_ends
import counter
import enemy
import wave_change

# The reasons why the service asks for another capture: code -> (ms to wait before it, the most captures that it asks for, the text for the phone). A spark or a heart hides the end of a bar for 0.1 to
# 0.4 s (gods-night videos, 10 pictures a second: REPORT, work order 130), so 0.4 s later is another picture. `board_moves` has no number of tries: 30 s after the move the service decides. `too_old` is about
# the time (core.py, confirm): the live frame was more than 3.0 s old when its checks ended; the number of its tries is the one of the live frames of a plan (core.TRIES).
WAIT_MS, LOOKS = 400, 3
AGAIN = {
    'board_moves': (1050, None, 'The board still moves.'),
    'bar_hidden': (WAIT_MS, LOOKS, 'Something is in front of an enemy HP bar. Looking again.'),
    'picture_moves': (WAIT_MS, LOOKS, 'The enemy picture moves. Looking again.'),
    'too_old': (WAIT_MS, None, 'The checks of this picture took too long. Looking again.'),
}


def _fingerprints(frame, arena):
    """wave_change.fingerprint as the tools make it, and the same with the HP bars as the service reads them."""
    plain, seen = wave_change.fingerprint(frame), bar_ends.read(frame, arena)
    return plain, dict(plain, bars=[[x0, x1, 0 if lower == '?' else lower] for x0, x1, lower, _ in seen], stack=[[lower, upper] for _, _, lower, upper in seen])


def _own(verdict, how, reason):
    """VERDICT of the tools, turned into `the same wave` by an own reading of the service (HOW)."""
    out = wave_change.Verdict('no', reason, False, verdict.share, 'same', verdict.sub_wave, verdict.sub_reason)
    out.own = how
    return out


def judge_frames(before, after, arena=False, moved=True):
    """wave_change.Verdict of two frames, with `own`: '' for the plain answer of the rule, else the reading of the service that decided (counter, coins, icon). ARENA and MOVED as in wave_change.judge."""
    (plain_old, old), (plain_now, now) = _fingerprints(before, arena), _fingerprints(after, arena)
    verdict = _judge(before, after, old, now, arena, moved)
    if verdict.changed == 'unsure':   # a bar that only the service calls unreadable (a third one: gods-night/b m42) must not hide that the tools see another wave
        tools = wave_change.judge(plain_old, plain_now, arena=arena, moved=moved)
        if tools.changed == 'yes':
            tools.own = ''
            return tools
    return verdict


def _judge(before, after, old, now, arena, moved):
    """The rule on the fingerprints OLD and NOW of the service, and the three readings."""
    verdict = wave_change.judge(old, now, arena=arena, moved=moved)
    verdict.own = ''
    if verdict.code == 'counter' and counter.same(before, after):
        again_ = wave_change.judge(old, dict(now, counter=old['counter']), arena=arena, moved=moved)   # the rest of the rule decides
        again_.own, again_.reason = 'counter', f'{again_.reason} (the scene behind the chest and coin counter moved, its digits are the same)'
        return again_
    if verdict.code not in ('between', 'picture') or verdict.sub_wave != 'same':
        return verdict
    if not arena and counter.same(before, after):
        icons = [wave_change.icon_of(frame) for frame in (before, after)]
        if not (all(map(wave_change.icon_known, icons)) and icons[0] != icons[1]):
            return _own(verdict, 'coins', f'the same bars, and the coin count did not step: no enemy died (only the picture changed, share {verdict.share:.2f})')
    elif arena and not moved and verdict.code == 'between':
        icons = [wave_change.icon_of(frame) for frame in (before, after)]
        if wave_change.icon_known(icons[0]) and icons[0] == icons[1]:
            return _own(verdict, 'icon', f'the same bars and the same skill icon `{icons[0]}` (the picture moved, share {verdict.share:.2f})')
    return verdict


def is_same(verdict):
    """The same wave, and every HP bar of it is still there: the only answer with which auto-wave goes on."""
    return verdict.changed == 'no' and not verdict.bar_changed and verdict.sub_wave == 'same'


def again(before, after, verdict):
    """A code of AGAIN when another capture of the screen of AFTER can give a clear answer in the place of VERDICT, else None. BEFORE, AFTER: the bars (rules.stack). A bar that could not be read on the
    frame BEFORE stays unknown whatever comes later, and what the frame shows clearly (another enemy, a refilled bar, an upper bar that is gone, a full bar without damage, a stepped count) is final."""
    if is_same(verdict) or not wave_change.readable(before):
        return None
    if _pieces(before, after):   # also when the rule calls a piece of a bar `another line-up`
        return 'bar_hidden'
    if verdict.changed == 'yes':
        return None
    if not wave_change.readable(after):
        return 'bar_hidden'
    if verdict.code in ('between', 'picture') and verdict.sub_wave == 'same':
        return 'picture_moves'
    return None


def _pieces(before, after):
    """True when every bar of AFTER lies inside a bar of BEFORE and one is missing or shorter: an effect at the end of a bar cuts it or hides all of it, and the rule sees `one enemy less` or `another
    place`. When an enemy really died, the captures that follow say so too."""
    inside = lambda now, old: old[0] - enemy.EDGE_SHIFT <= now[0] and now[1] <= old[1] + enemy.EDGE_SHIFT   # noqa: E731
    shorter = lambda now: not any(abs(now[0] - old[0]) <= enemy.EDGE_SHIFT and abs(now[1] - old[1]) <= enemy.EDGE_SHIFT for old in before)   # noqa: E731
    return len(after) <= len(before) and all(any(inside(now, old) for old in before) for now in after) and (len(after) < len(before) or any(map(shorter, after)))
