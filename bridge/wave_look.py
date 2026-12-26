"""Work order 130 (issue #82): the wave answer of the service, and when another capture can help.

The rule is the one of the tools (wave_change.judge: one signal for the tools and the service, work order 126). The service asks it with the HP bars as IT reads them (bar_ends.py: in a stage a bar
behind a shield ring is read from its two gold ends; in the arena only what the tools read). That is the only thing the service adds. The bars and the enemy picture are the two witnesses of the rule,
and the rule alone says `the same wave`: with the same bars AND the same picture.

NO OTHER READING DECIDES (review 130 round 1, High; the decision of the commander, the strict one). Round 1 of this order let three second readings turn an answer of the rule into `the same wave`:
the digits of the chest and coin counts where the rule saw a step of a count (`counter`), the same digits where the enemy picture had changed (`coins`), and the skill icon between the two picture
limits in the arena (`icon`). The reading `coins` gave a GO on ANOTHER enemy: for two captures without a move (the planning frame and the live frame) a full bar before and after is `same` for the
HP bars, so `the same bar places, every bar full and another enemy picture` (a `yes` of the rule) became `the same wave` whenever the two counts showed the same digits (the review: 10 of 10 pairs
made of recorded frames, over HTTP). The count was the only witness there, and nobody has proven on the phone that it steps before the next enemy shows. So now:
  * an `unsure` or a `yes` of the rule is never made `the same wave` by a count, an icon or anything else. Auto-wave stops, or the service asks for another capture, which is judged from zero;
  * a `yes` of the tools on THEIR bars stays `yes` when the service reads `unsure` (judge_frames);
  * the digits of the counts are still read (counter.py), but only as a NOTE for the log and for the text of the stop (`note`): `counter` = the rule says that a count stepped and its digits are the
    same (the scene behind the numbers moved), `coins` = the picture changed, every bar is at its place and not higher, and the digits are the same. is_same never reads the note. After a phone
    session the two frames of each note can be looked at: that is the evidence that a later order needs before a count may decide anything.
The cost on the recorded moves of one wave (REPORT, work order 130 round 2): `plan`, `confirm` and `result` all go on for 122 of 238 stage moves (round 1: 140; before this order: 90).

What the bars of the service change in the answer of the rule, and why that is no second reading: where the tools find no bar or a piece of one (an effect in front of an end: they call the piece a
bar at another place), the rule had nothing to compare or compared the wrong thing. With the whole bar it still needs the same picture (a share of enemy.SAME_SHARE or less) for `the same wave`.
Measured (round 2): on the recorded pairs of frames of ONE wave the whole bar makes `the same wave` out of a `yes` of the tools on 15 (a heart in front of one end of the bar; the picture changed by a
share of 0.00 to 0.04), and on none of the 1,099 recorded captures after a real wave change or an ended bar.

`again` names what another capture of the same screen can clear. It decides only if the service ASKS for one; that capture is judged from zero, by the same rule.

`another_enemy` (work order 162) is for ONE question to the user, and there the digits of the counts are a witness: no plan, no GO, no judgement and no other answer of this module reads it.
"""
import bar_ends
import counter
import enemy
import wave_change

# The reasons why the service asks for another capture: code -> (ms to wait before it, the most captures that it asks for, the text for the phone). A spark or a heart hides the end of a bar for 0.1 to
# 0.4 s (gods-night videos, 10 pictures a second: REPORT, work order 130), so 0.4 s later is another picture. `board_moves` has no number of tries: 30 s after the move the service decides. `too_old` is about
# the time (core.py, confirm): the live frame was more than 3.0 s old when its checks ended; the number of its tries is the one of the live frames of a plan (core.TRIES).
WAIT_MS, LOOKS = 400, 3
OTHER_SHARE = 0.5   # `another_enemy`: from this share of the enemy picture on it is another enemy, whatever his HP bar says. The largest share inside one wave that the counts do not explain: 0.378 (7,098 recorded pairs)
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


def judge_frames(before, after, arena=False, moved=True):
    """wave_change.Verdict of two frames: the rule of the tools on the HP bars as the service reads them, and nothing else. `note` ('' | 'counter' | 'coins') is what the digits of the two counts would
    say (the module text); no answer depends on it. ARENA and MOVED as in wave_change.judge."""
    (plain_old, old), (plain_now, now) = _fingerprints(before, arena), _fingerprints(after, arena)
    verdict = wave_change.judge(old, now, arena=arena, moved=moved)
    if verdict.changed == 'unsure':   # a bar that only the service calls unreadable (a third one: gods-night/b m42) must not hide that the tools see another wave
        tools = wave_change.judge(plain_old, plain_now, arena=arena, moved=moved)
        if tools.changed == 'yes':
            verdict = tools
    verdict.note = _note(before, after, verdict, arena)
    return verdict


def _note(before, after, verdict, arena):
    """'counter' or 'coins' when the rule does NOT say `the same wave`, the HP-bar answer is `same` and the digits of both counts are the same on the two frames; else ''. A note for the log and for
    the text of a stop. It is no witness (the module text)."""
    if arena or verdict.changed != 'unsure' or verdict.sub_wave != 'same' or verdict.code not in ('counter', 'between', 'picture') or not counter.same(before, after):
        return ''
    return 'counter' if verdict.code == 'counter' else 'coins'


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


def another_enemy(before, after):
    """Work order 162 (review 159, M1): does the planning frame AFTER show another enemy than BEFORE, the newest frame that surely shows the enemy of this wave? (True | False | None, why): another one, the
    same one, not clear. Only for the question of auto-wave with Enemy read OFF (core.Bridge._other_enemy): a wrong answer is one question too many or one too few, and never `the same wave`. A stage only
    (in the arena the read of the defender holds), and both frames show an enemy HP bar.

    The rule of the tools says it, as `judge_frames` has it. The chest and coin counts are the second witness, because a battle begins with 0 coins and each enemy that dies gives some:
      * other digits: an enemy died since, or another battle has begun. Another enemy, but for a frame with one bar less (one of several enemies died: the same wave);
      * the same digits, coins above 0, and each bar at its old place: the same battle, and nobody died. The same enemy, also when its picture is another one (its next bar, a sign that turns in front of it).
        The FIRST enemy of another battle never has this: its count says 0;
      * 0 and 0 (two battles of one wave each), or no counts (a practice stage): the pictures alone. A `yes` of the rule with another enemy PICTURE (a sign in front of the end of a bar makes a `yes` by the
        place alone, with the same picture), or a share of OTHER_SHARE, also when a bar is not full: the user has hit the new enemy by hand before he tapped Auto.
    Measured on the recorded planning frames of stages, each with the next one, 525 pairs in 221 waves (REPORT, work order 162 round 2): True on 198 of 206 changes, and on 0 of 319 pairs of one wave. The
    `yes` of the rule alone: on 197, and on 21 of the 319 (15 of them the next bar of a boss)."""
    verdict, digits = judge_frames(before, after, moved=False), counter.same(before, after)
    unclear = False if verdict.changed == 'no' else None
    if verdict.code == 'fewer':
        return unclear, verdict.reason
    if digits is False:
        return True, f'the chest or the coin count is another one ({verdict.reason})'
    if digits and counter.collected(after) and _stand(before, after):
        return False, 'the same bar places, and the chest and coin counts did not change'
    if verdict.share >= (enemy.NEW_SHARE if verdict.changed == 'yes' else OTHER_SHARE):
        return True, verdict.reason
    return unclear, verdict.reason


def _stand(before, after):
    """True when AFTER has as many enemy HP bars as BEFORE, each at its old place, as the service reads them."""
    old, now = bar_ends.read(before), bar_ends.read(after)
    return len(old) == len(now) and all(abs(a[0] - b[0]) <= enemy.EDGE_SHIFT and abs(a[1] - b[1]) <= enemy.EDGE_SHIFT for a, b in zip(old, now))
