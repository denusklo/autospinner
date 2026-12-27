"""Work order 172 (issue #165): what a plan clears, for the line at the top of the screen of the phone (`首消: 木4 火3 | 之後: 暗3 心2+5`).

The field `clears` of a plan answer: the groups of the first batch, and those of all later batches together. The numbers are the ones of plan_replay.py, the count of a finished plan by code that is not the
solver, and only when that count says what the plan says (`plan_replay.groups`). Nothing is counted here. It is a text for the eyes: it opens nothing, and a plan without it is a plan.

And issue #166, the switch "no Go" of the app: which lines of `warnings` only inform (`infos`).
"""
import board_pane
import phone_texts
import plan_replay
import spin_one

ORDER = 'wfgldh'   # the rune types in the order of the panel of the app


def clears(batches):
    """`clears` of the BATCHES of plan_replay.groups: {first, later}, each a list of {base, groups}. The batches stay in their order. In one batch the largest group comes first, then the order of the panel. A
    type has one entry in each part, at the place of its first group; `groups` has how many runes each of its groups has."""
    def by_type(some):
        out = {}
        for batch in some:
            for letter, runes in sorted(batch, key=lambda group: (-group[1], ORDER.index(group[0]))):
                out.setdefault(letter, []).append(runes)
        return [dict(base=letter, groups=runes) for letter, runes in out.items()]
    return dict(first=by_type(batches[:1]), later=by_type(batches[1:]))


def field(text, first_only, log):
    """{'clears': ...} for the plan of the solver log TEXT, or {} when nobody can say it: the count of plan_replay.py differs from the plan, or this code has a fault. Then the app shows no line, and LOG gets the
    reason. FIRST_ONLY: the wave is under the green grid, where only the first batch clears."""
    try:
        problem, batches = plan_replay.groups(text, first_only)
        if problem is None:
            return dict(clears=clears(batches))
    except Exception as error:   # never a reason to lose a plan
        problem = f'{type(error).__name__}: {error}'
    log(f'no line about what the plan clears: {problem}')
    return {}


# ---- the switch "no Go" of the app -------------------------------------------------------------------------------------------------------
def infos(warnings, runes):
    """`infos` of a preview plan: the lines of its WARNINGS that ONLY INFORM. With the switch a tap on Plan plays the path at once, and nobody looks at it before; so the app waits for Go when a line of `warnings` is
    not named here. RUNES: the lines of this plan about the wished and the kept rune types (`_rune_lines` of core.py).

    The list is closed: a line that nobody put into it, also one of a later order, needs the eye of the user. What it names is what auto-wave plays without his eye: the green grid (while no live wave has proven it,
    the line of `first_live` beside it holds the plan), 2消 or 轉化 for one turn that a move surely used up, and the counts of a wish or a chance that he chose himself. PROTOCOL.md has the verdict for each line."""
    known = {spin_one.FIRST_BATCH_LINE, *(text for word, text in phone_texts.TURN.items() if 'kept' not in word), *runes}   # (`kept`: nobody saw if the last move was played)
    return [line for line in warnings if line in known]


# ---- the square of the line --------------------------------------------------------------------------------------------------------------
# Lamp.RESULT of android/.../ui/HiddenFrames.kt, in pixels of the screen (1080x2340). The app looks for this square on each picture, and the service looks for it too, as for the one of the board pane.
# test_plan_result.py reads the Kotlin files and compares.
SQUARE = (68, 24)
POINTS = board_pane.points(SQUARE)


def square(frame):
    """True when the 540x1170 FRAME (BGR) shows the square: the picture was taken while the line was on the screen. The line stands above the battle, but the text reader (turn.scan) reads the whole picture."""
    return board_pane.square(frame, POINTS)
