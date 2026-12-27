"""Issue #179: which rune types does the team clear in twos (2消)? The boards after the moves say it.

The owner does not always know it. On 2026-12-27 he tried three sets by hand, and with a wrong one a plan counts combos that the game does not make. For each set of types a replay of the played route says which runes
stay on the board, and where. The board at rest after the move fits the right set, and a wrong one badly. This module compares them over the last moves. core.Bridge._pairs_fit makes ONE line for the user of it: it
never changes a rule, a plan or a GO.

  A SET    the types that clear in twos, in every batch, in the first one only, or in each one but the first (plan_replay.twos_in): 190 sets, the one without a type with them.
  A MOVE   each rune that stays speaks for a set when it lies where that set says, and against it when it does not (HIT, MISS). Nobody knows the runes that fall in: they say nothing, and one of them can clear on its
           way and move others. An enemy or a card can change the board after the move, and the finger can lose a corner: then no set fits. So one move never takes more than MOST from a set (BROKEN, `_points`).
  A LINE   only when two moves (WRONG) speak against the set of the rules: it fails there, and another set explains the board and is clearly better (`_against`). Then the line names the types that surely clear in twos
           (SURE), and those of the rules that surely do not. Each type that it names needs a move that shows it: one that speaks against every set that says the other thing. A type that no board has shown is not named.
  WHICH    the last six moves of this battle (MOVES), and only those that were played with the 2消 that the rules have now. A new set of the user has not been tried yet, and what the boards said before he said it can be old:
           a card gives some 2消 for a few turns. A 2消 for one turn is never judged.

Measured (ISSUES-B.md, 2026-12-28). 80 recorded battles without 2消, 511 moves: no line. The owner's battle of 2026-12-27 with the wrong set 水 木: after the second move `木 心, not 水 木`, the set that he found by
trying. With another ally, whose team clears 火 木 心 in twos, and no 2消 set: from the third move on. With the right set: no line. The 80 battles with a set that nobody has there (four sets): 119 lines on 2,044 moves,
and one of them names a type that does not clear in twos. The limits are not at an edge: GOOD from 3 to 5 and CLEARLY from 7 to 9 give no line in the 80 battles either. It is slow to speak: in 150 made battles of six
moves, with paths that were not made for a wrong set, it spoke in 35, and never said a wrong type. golden/twos-moves.json has the boards of the recorded moves, and test_twos_fit.py plays them again.
"""
from collections import deque
import itertools
import math

import plan_replay
import rules

LETTERS = 'wfgldh'
SETS = [frozenset(some) for n in range(7) for some in itertools.combinations(LETTERS, n)]   # the first one is the empty one
RIGHT, BROKEN = 0.85, 0.1            # how often a rune that stays lies where the RIGHT set says; how often a board fits no set at all
HIT, MISS = math.log(RIGHT * 6), math.log((1 - RIGHT) / 5 * 6)   # what one rune says, against a rune of any of the six types by chance
MOST = 6.0                           # the most that one move takes from a set: two moves are worth more than one odd one
GOOD, CLEARLY = 4.0, 8.0             # a set EXPLAINS a board from GOOD on: 3 runes in place and none beside it, or 6 and 3. Below 0 it FAILS: the board fits it worse than by chance. CLEARLY better: so much more
WRONG, MOVES, SURE = 2, 6, 0.99


def _play(board, sets, kind, still, dead, last, batch=1):
    """[(sets, the runes that stay)]: the SETS that clear the same runes of BOARD ({cell: letter}, the board that the finger leaves), from batch number BATCH on. A cell that is not there holds a rune that fell in."""
    lines = {cell: plan_replay.FROZEN if rune in dead else rune for cell, rune in board.items()}
    twos = kind == 'all' or (kind == 'first') == (batch == 1)
    beside = {rune for (x, y), rune in lines.items() if twos and (lines.get((x + 1, y)) == rune or lines.get((x, y + 1)) == rune)}   # only a type with two runes side by side can make a difference now
    alike, out = {}, []
    for one in sets:
        alike.setdefault(one & beside, []).append(one)
    for two, same in alike.items():
        cells = plan_replay.in_line(lines, two, still) if last is None or batch <= last else ()
        out += _play(plan_replay.fallen(board, cells), same, kind, still, dead, last, batch + 1) if cells else [(same, board)]
    return out


def fits(text, rows, grid=False):
    """{(kind, set): (runes in place, runes that stay)} for each set: the move of the plan log TEXT against ROWS, the board at rest after it (five texts of six letters; `?`: a rune with a mark, nobody reads it). GRID:
    under the green grid only the first batch clears. None: the log does not say the move, or it has a rune that no count knows."""
    plan = plan_replay.played(text)
    if plan is None:
        return None
    before, path, still, dead = plan
    after, out = plan_replay.moved(before, path, plan_replay.turns(text)), {}
    for kind in plan_replay.KINDS:
        for same, rest in _play(after, SETS if kind == 'all' else SETS[1:], kind, still, dead, 1 if grid else None):
            stay = [(rows[y][x], rune) for (x, y), rune in rest.items() if rune != plan_replay.FROZEN and rows[y][x] != '?']
            out.update({(kind, one): (sum(seen == rune for seen, rune in stay), len(stay)) for one in same})
    return out


def _worth(found):
    """{(kind, set): what the runes of one move say for it} of `fits`: above 0 the board fits it better than by chance."""
    return {one: here * HIT + (stay - here) * MISS for one, (here, stay) in found.items()}


def _points(worth):
    """The same against the best set, for the sum of the moves: 0 for the best one, at most MOST less for each other one, and nearly nothing between sets that all fail."""
    said = {one: math.log((1 - BROKEN) * math.exp(value) + BROKEN) for one, value in worth.items()}
    best = max(said.values())
    return {one: max(value - best, -MOST) for one, value in said.items()}


def _against(worth, some, others):
    """True when the move with `_worth` WORTH speaks against each of the sets SOME: all of them fail, and one of OTHERS explains the board and is clearly better."""
    bad, good = max(worth[one] for one in some), max(worth[one] for one in others)
    return bad < 0 and good >= GOOD and good - bad >= CLEARLY


def _rule(value):
    """(the types, the kind) of the 2消 VALUE of the rules, or None for one that counts for one turn."""
    if value is None:
        return frozenset(), 'all'
    if rules.one_turn(value)[1]:
        return None
    types, kind = rules.twos(value)
    return frozenset(rules.members(types)), kind


class Fit:
    """The moves of this battle that say it."""
    def __init__(self):
        self.moves = deque(maxlen=MOVES)   # (the rule of the move, `_worth`, `_points`)

    def add(self, value, found):
        """A move that was played with the 2消 VALUE of the rules (None: without one). FOUND: `fits`."""
        if found:
            worth = _worth(found)
            self.moves.append((_rule(value), worth, _points(worth)))

    def says(self, value):
        """(the types that surely clear in twos, the types of the 2消 VALUE that surely do not), as texts of letters, when the boards do not fit VALUE and another set explains them. None: nothing to say."""
        rule = _rule(value)
        mine = list(itertools.takewhile(lambda move: move[0] == rule, reversed(self.moves)))
        moves = [worth for _, worth, _ in mine]
        if rule is None or sum(_against(worth, [(rule[1] if rule[0] else 'all', rule[0])], worth) for worth in moves) < WRONG:
            return None
        total = {one: sum(points[one] for *_, points in mine) for one in moves[0]}
        best = max(total.values())
        weight = {one: math.exp(value - best) for one, value in total.items()}

        def share(letter):
            return sum(value for (_, one), value in weight.items() if letter in one) / sum(weight.values())

        def shown(letter, twos):
            this, other = ([one for one in moves[0] if (letter in one[1]) == says] for says in (twos, not twos))
            return any(_against(worth, other, this) for worth in moves)
        clear = [letter for letter in LETTERS if share(letter) >= SURE and shown(letter, True)]
        three = [letter for letter in LETTERS if letter in rule[0] and share(letter) <= 1 - SURE and shown(letter, False)]
        return (''.join(clear), ''.join(three)) if three or set(clear) - rule[0] else None
