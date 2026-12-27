"""Work order 130 (issue #82): the wave answer of the service, and when another capture can help.

The rule is the one of the tools (wave_change.judge: one signal for the tools and the service, work order 126). The service asks it with the HP bars as IT reads them (bar_ends.py: in a stage a bar
behind a shield ring is read from its two gold ends; in the arena only what the tools read). That is the only thing the service adds. The bars and the enemy picture are the two witnesses of the rule,
and the rule alone says `the same wave`: with the same bars AND the same picture.

NO OTHER READING DECIDES ABOUT THE ENEMY (review 130 round 1, High; the decision of the commander, the strict one). Round 1 of this order let three second readings turn an answer of the rule into `the same wave`:
the digits of the chest and coin counts where the rule saw a step of a count (`counter`), the same digits where the enemy picture had changed (`coins`), and the skill icon between the two picture
limits in the arena (`icon`). The reading `coins` gave a GO on ANOTHER enemy: for two captures without a move (the planning frame and the live frame) a full bar before and after is `same` for the
HP bars, so `the same bar places, every bar full and another enemy picture` (a `yes` of the rule) became `the same wave` whenever the two counts showed the same digits (the review: 10 of 10 pairs
made of recorded frames, over HTTP). The count was the only witness there. So:
  * another picture is never made `the same wave` by a count, an icon or anything else. Auto-wave stops, or the service asks for another capture, which is judged from zero. (Two battles begin with 0 coins:
    the same digits, another enemy. Recorded 2026-12-26, 12:31);
  * a `yes` of the tools on THEIR bars stays `yes` when the service reads `unsure` (judge_frames);
  * the same digits beside another picture are only a NOTE for the log (`note`): `coins` = the picture changed, every bar is at its place and not higher, and the digits are the same, `coins_yes` (issue #113) = the
    rule says that this is another enemy, and the digits are the same: another battle, or a rule that was wrong. is_same never reads it.

THE DIGITS SAY IF A COUNT STEPPED (issue #90). The rule asks that of the scene behind the two numbers (its answer `counter`), and there clouds, rays, books and the sign on the key of the free stage move. That was no
answer about the enemy: the bars and the picture had both said `the same` before it. So with the same digits, or with the lit key of the free stage on both frames (it has no counts), the rule is asked again without
that scene. With another digit the count stepped, also where the rule did not see it. Digits that nobody can read: the scene counts, as before.
Measured on the recordings of the phone (2026-12-28). That scene alone stopped 29 of 970 pairs of one still screen, and 25 of 664 on the free stage: none of them now, and on none is a digit another one. The next
enemy: `same` on 0 of 1,024 captures, and on 0 of the 75 after an ended bar, as before; on 15 of them the count had stepped and the rule did not see it. And the count steps BEFORE the next enemy shows: on each of the
84 kills in the videos of gods-night (10 pictures a second) at least 2.5 s before a bar of his stands there. (On 9 captures the old digits stand beside damage numbers and flying coins: there is no next enemy on them.)

What the bars of the service change in the answer of the rule, and why that is no second reading: where the tools find no bar or a piece of one (an effect in front of an end: they call the piece a
bar at another place), the rule had nothing to compare or compared the wrong thing. With the whole bar it still needs the same picture (a share of enemy.SAME_SHARE or less) for `the same wave`.
Measured (round 2): on the recorded pairs of frames of ONE wave the whole bar makes `the same wave` out of a `yes` of the tools on 15 (a heart in front of one end of the bar; the picture changed by a
share of 0.00 to 0.04), and on none of the 1,099 recorded captures after a real wave change or an ended bar.

THE BAR ITSELF IS A WITNESS (work order 167, issue #146). It is the first witness of the rule and no second reading: a new enemy and a new bar stand at 100 percent, so a bar at its place that is lower
after ONE move and surely below full is the bar of the same enemy, also when a sign turned in front of it or a book flew behind the count (wave_change.by_the_bar, the one place of this). The service
gives the rule what it needs for that and no tool gives: the limits of the bars (bar_ends.seen), NEAR (only this one move, or nothing, lies between the two frames), and the digits of the counts. These
can only take the witness away: with another digit an enemy died, and the bar proves nothing. The same digits still prove nothing alone (the notes above).

`again` names what another capture of the same screen can clear. It decides only if the service ASKS for one; that capture is judged from zero, by the same rule.

`another_enemy` (work order 162) is for ONE question to the user, and there the digits of the counts are a witness: no plan, no GO, no judgement and no other answer of this module reads it.
"""
import numpy as np

import bar_ends
import counter
import enemy
import screen
import wave_change

# The reasons why the service asks for another capture: code -> (ms to wait before it, the most captures that it asks for, the text for the phone). A spark or a heart hides the end of a bar for 0.1 to
# 0.4 s (gods-night videos, 10 pictures a second: REPORT, work order 130), so 0.4 s later is another picture. `board_moves` has no number of tries: 30 s after the move the service decides. `too_old` is about
# the time (core.py, confirm): the live frame was more than 3.0 s old when its checks ended; the number of its tries is the one of the live frames of a plan (core.TRIES). `grid_hidden` (work order 166) is about
# the board: the user said that the green grid is there, and the picture does not show it. `grid_doubt`: under the grid the cell reader flags a rune that is a saved plain one; the grid pulses, so another
# moment reads it right. `lock_sparkle` (issue #185): the light of a locked rune sparkles, and a spark lay over the rune beside it. Two captures: the app takes no smaller number.
WAIT_MS, LOOKS = 400, 3
OTHER_SHARE = 0.5   # `another_enemy`: from this share of the enemy picture on it is another enemy, whatever his HP bar says. The largest share inside one wave that the counts do not explain: 0.378 (7,098 recorded pairs)
AGAIN = {
    'board_moves': (1050, None, 'The board still moves.'),
    'bar_hidden': (WAIT_MS, LOOKS, 'Something is in front of an enemy HP bar. Looking again.'),
    'picture_moves': (WAIT_MS, LOOKS, 'The enemy picture moves. Looking again.'),
    'too_old': (WAIT_MS, None, 'The checks of this picture took too long. Looking again.'),
    'grid_hidden': (WAIT_MS, 2, 'The picture does not show the green grid. Looking again.'),
    'grid_doubt': (WAIT_MS, 2, 'A rune is not clear under the green grid. Looking again.'),
    'lock_sparkle': (WAIT_MS, 2, 'A rune beside a locked one is not clear. Looking again.'),
}


def _fingerprints(frame, arena):
    """wave_change.fingerprint as the tools make it, and the same with the HP bars as the service reads them, and their limits (work order 167)."""
    plain, seen = wave_change.fingerprint(frame), bar_ends.seen(frame, arena)
    return plain, dict(plain, bars=[[x0, x1, 0 if lower == '?' else lower] for x0, x1, lower, _, _ in seen], stack=[[lower, upper] for _, _, lower, upper, _ in seen],
                       limits=[limits for *_, limits in seen])


def judge_frames(before, after, arena=False, moved=True, near=False, earlier=None):
    """wave_change.Verdict of two frames: the rule of the tools on the HP bars as the service reads them. `digits` is what counter.same says of the two counts (None in the arena): if a count stepped (issue #90), and
    nothing else. `note` ('' | 'coins' | 'coins_yes') is what they would say against the rule (the module text); no answer depends on the note. ARENA and MOVED as in wave_change.judge.
    NEAR (work order 167): the caller knows that nothing but this one move, or nothing at all, lies between the two frames; then the bars are a witness for the same enemy (wave_change.by_the_bar).
    EARLIER: another capture of the same untouched screen as BEFORE (the planning frame of the move): a sign that turns can hide the end of a bar on one of the two (`_together`).
    The verdict also has BEFORE (every bar before the move), KNOWN (each of them has a number or limits), NOW (the fingerprint of AFTER) and HELD (only the counts could not be read)."""
    (plain_old, old), (plain_now, now) = _fingerprints(before, arena), _fingerprints(after, arena)
    if near and earlier is not None and not arena:
        old = _together(old, _fingerprints(earlier, arena)[1])
    digits = None if arena else counter.same(before, after)
    if digits is False:   # issue #90: a digit is another one, so the count stepped, also where that moved too few pixels for the rule
        now = dict(now, counter=(np.array(old['counter']) + 255).tolist())
    verdict = wave_change.judge(old, now, arena=arena, moved=moved, near=near, digits=digits if near else None)
    if verdict.code == 'counter' and (digits or digits is None and not arena and screen.preview_key(before) == screen.preview_key(after) == 'lit'):   # no count stepped where each digit is the same, or where no count is
        verdict = wave_change.judge(old, dict(now, counter=old['counter']), moved=moved, near=near, digits=digits if near else None)
    if verdict.changed == 'unsure' and not (near and wave_change.surely_damaged(now)):   # a bar that only the service calls unreadable (a third one: gods-night/b m42) must not hide that the tools see another wave
        tools = wave_change.judge(plain_old, plain_now, arena=arena, moved=moved)
        if tools.changed == 'yes':
            verdict = tools
    verdict.digits, verdict.note = digits, _note(verdict, digits)
    verdict.held = verdict.held and counter.same(before, before) is True   # a stage without counts has nothing to show on another capture
    verdict.now, verdict.before = now, wave_change.stack_of(old)   # the fingerprint of AFTER (`bar_rests`), and every bar before the move, also those that EARLIER completed
    verdict.known = wave_change.readable(verdict.before) or (bool(old['limits']) and None not in old['limits'])   # another capture after the move can still say something (`again`)
    return verdict


def bar_rests(first, verdict):
    """Work order 167: True when every enemy HP bar stands on FIRST where it stands on the frame AFTER of VERDICT: two captures of one still board that are 1 s apart or more (the two that settle the
    screen). A bar that still falls while the team attacks says nothing about the enemy that will stand there: demo703 shows one at 98 percent behind a damage number, and the enemy was dead on the
    next capture. None: nobody can say it, because something is in front of a bar on FIRST (issue #156, L5: the bar can stand still, and the text for the phone must not say that it moves)."""
    one = _fingerprints(first, False)[1]
    if wave_change.bars_rest(one, verdict.now):
        return True
    return None if not one['limits'] or None in one['limits'] or len(one['limits']) != len(verdict.now['limits']) or not placed(first) else False


def _together(last, first):
    """The fingerprint LAST with the HP bars of one untouched screen from two captures of it: LAST and FIRST, an earlier one (nothing was played between the two). A bar that LAST does not show, or of
    which it shows a piece, comes from FIRST; a bar without a number has the limits of both. LAST stays as it is when it has a bar that FIRST has not, and where the two speak against each other: then
    something did change between them, and the later one counts."""
    near = lambda one, two, room: abs(one[0] - two[0]) <= room and abs(one[1] - two[1]) <= room   # noqa: E731
    inside = lambda piece, bar: bar[0] - enemy.EDGE_SHIFT <= piece[0] and piece[1] <= bar[1] + enemy.EDGE_SHIFT   # noqa: E731
    if not all(any(inside(piece, bar) for bar in first['bars']) for piece in last['bars']):
        return last
    bars, stack, limits = [], [], []
    for place, values, known in zip(first['bars'], first['stack'], first['limits']):
        n = next((n for n, bar in enumerate(last['bars']) if near(bar, place, enemy.CAP_SHIFT)), None)
        if n is not None:
            own, room = last['stack'][n], last['limits'][n]
            both = None if known is None else known if room is None else (max(known[0], room[0]), min(known[1], room[1]))
            if enemy.active(*own) != '?' or (own[1] is None) != (values[1] is None) or both is None or both[0] > both[1]:
                place, values, known = last['bars'][n], own, room
            else:
                values, known = values if both == known else own, both
        bars.append(place)
        stack.append(values)
        limits.append(known)
    return dict(last, bars=bars, stack=stack, limits=limits)


def _note(verdict, digits):
    """'coins' when the rule does NOT say `the same wave` because of the enemy picture, the HP-bar answer is `same` and the digits of both counts are the same on the two frames (DIGITS); 'coins_yes' when the rule
    says `another enemy` beside the same digits; else ''. A note for the log. It is no witness (the module text)."""
    if digits and verdict.changed == 'yes':
        return 'coins_yes'
    return 'coins' if digits and verdict.changed == 'unsure' and verdict.sub_wave == 'same' and verdict.code in ('between', 'picture') else ''


def is_same(verdict):
    """The same wave, and every HP bar of it is still there: the only answer with which auto-wave goes on."""
    return verdict.changed == 'no' and not verdict.bar_changed and verdict.sub_wave == 'same'


def again(before, after, verdict):
    """A code of AGAIN when another capture of the screen of AFTER can give a clear answer in the place of VERDICT, else None. BEFORE, AFTER: the bars (rules.stack). A bar that could not be read on the
    frame BEFORE stays unknown whatever comes later, and what the frame shows clearly (another enemy, a refilled bar, an upper bar that is gone, a full bar without damage, a stepped count) is final."""
    whole = wave_change.readable(before)
    if is_same(verdict) or not (whole or getattr(verdict, 'known', False)):
        return None
    if whole and _pieces(before, after):   # also when the rule calls a piece of a bar `another line-up`
        return 'bar_hidden'
    if verdict.changed == 'yes':
        return None
    if verdict.held or (verdict.code in ('between', 'picture') and verdict.sub_wave == 'same'):   # (work order 167: also with a bar whose limits alone say that it is not higher)
        return 'picture_moves'
    if not wave_change.readable(after):
        return 'bar_hidden'
    return None


def placed(frame, arena=False):
    """Issue #130: True when each enemy HP bar of FRAME shows both of its ends (enemy.whole_bar: the gold ornament at each end; the right one can be under the box at the right). A heart in front of ONE end makes a
    shorter bar of the rest, and a full bar then has a number: 235 to 313, 100 percent, in the place of 228 to 313. The next picture has the whole bar `at another place`, and the rule calls it another enemy. So
    such a picture is not the one of a plan when there is a better one (`completes`; core.Bridge._ends_first). It decides nothing else. No bar at all: True, because other rules look at that. On the recorded
    planning pictures it is False on 2 of the 194 of the app (a heart on both), and on none of the 1,250 of the PC tools that show a bar."""
    small = enemy.small_frame(frame)
    return all(enemy.whole_bar(small, x0, x1) for x0, x1, *_ in bar_ends.read(small, arena))


def completes(cut, frame, arena=False):
    """Issue #130: True when FRAME shows the enemy of CUT with his whole bars, where CUT shows a shorter bar with a number, because something stands in front of one end of it (`placed`): two captures of a screen that
    nobody touched. The ONE rule says it, with the whole bar in the place of the shorter one (`_together`): the same places, the same picture, no step of a count. But the whole bar must not speak for the one that
    it replaces: the fill of EACH bar ends on the same column on the two (READ_COLUMNS), so a bar that ended in between never counts, and a bar without a number or limits never does. No digit of the counts is
    another one either."""
    piece, whole = (_fingerprints(one, arena)[1] for one in (cut, frame))
    ends = [[limits and (bar[0] + limits[0], bar[0] + limits[1], upper is None) for bar, (_, upper), limits in zip(one['bars'], one['stack'], one['limits'])] for one in (piece, whole)]
    if not placed(frame, arena) or len(ends[0]) != len(ends[1]) or not all(a and b and a[2] == b[2] and max(abs(a[0] - b[0]), abs(a[1] - b[1])) <= wave_change.READ_COLUMNS for a, b in zip(*ends)):
        return False
    return counter.same(cut, frame) is not False and is_same(wave_change.judge(_together(piece, whole), whole, arena=arena, moved=False))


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
        place alone, with the same picture), or with full bars at other places (`_elsewhere`: small enemies change less than a quarter of the scene; review 159 round 2, R2-L1), or a share of OTHER_SHARE, also
        when a bar is not full: the user has hit the new enemy by hand before he tapped Auto.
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
    if verdict.share >= (enemy.NEW_SHARE if verdict.changed == 'yes' else OTHER_SHARE) or (verdict.changed == 'yes' and verdict.code == 'place' and _elsewhere(before, after)):
        return True, verdict.reason
    return unclear, verdict.reason


def _elsewhere(before, after):
    """True when the full bars of AFTER are another line-up by their places alone: NONE of them stands at the place of a bar of BEFORE, and one has BOTH ends at another place than each old one, or two of them
    have a new place. A sign in front of a bar moves ONE end of ONE bar. A bar that an effect had hidden as a whole comes back beside the old ones, which stand where they stood: two of the 7,098 recorded pairs
    of one wave, so one old place is enough for `no`."""
    old, now = bar_ends.read(before), bar_ends.read(after)
    far = lambda a, b: abs(a - b) > enemy.EDGE_SHIFT   # noqa: E731
    new = [n for n in now if all(far(n[0], o[0]) or far(n[1], o[1]) for o in old)]
    return len(new) == len(now) and (len(new) > 1 or any(all(far(n[0], o[0]) and far(n[1], o[1]) for o in old) for n in new))


def _stand(before, after):
    """True when AFTER has as many enemy HP bars as BEFORE, each at its old place, as the service reads them."""
    old, now = bar_ends.read(before), bar_ends.read(after)
    return len(old) == len(now) and all(abs(a[0] - b[0]) <= enemy.EDGE_SHIFT and abs(a[1] - b[1]) <= enemy.EDGE_SHIFT for a, b in zip(old, now))
