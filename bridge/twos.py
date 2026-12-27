"""Work order 171 (issue #164): how long 2消 (`--2-match`, the runes that clear in twos) counts. The owner: "sometimes the 2消 is a team skill so it should stay whole battle but sometimes it is only for one
wave [...] for once round (一回合)".

  * without the key `1 turn`: for the BATTLE. It stays after the wave step `next`, where each other rule goes away. It goes away when the battle ends, in a new session, and when the user says another set.
  * with `1 turn` (`w,f,turn`): for ONE played move. A 2消 of the battle that stood there before comes back after it.

This module is the memory of one session for that, beside `Session.flags`, which always holds the 2消 that counts NOW. It reads no picture but the coin count and plans nothing.

Only for an app that says at the session start that it knows both (`twos_stay`, PROTOCOL.md "2消 for the battle or for one turn"): the service changes the rules by itself here, so such an app must take the
set from each answer (`rules_now.flags`). For each other client 2消 is a rule of one wave, as before, and nothing of this module changes an answer.
"""
import counter
import rules

NAME = '--2-match'


def _same(one, two):
    """True when the two values say the same colours in the same batches, for the battle or for one turn."""
    (a, first), (b, second) = rules.twos(one), rules.twos(two)
    return first == second and set(rules.members(a)) == set(rules.members(b))


class Twos:
    def __init__(self, on):
        self.on = on          # the app knows the two (`twos_stay`)
        self.older = None     # the 2消 of the battle below one for a turn
        self.coins = False    # a frame of this battle has shown more than 0 coins
        self.check = ''       # why 2消 is to check: it was said in another battle than the one that the frames show now
        self.word = ''        # what the next plans say about 2消 for one turn (`says`)
        self.fresh = False    # the step `next` was made, and no picture came since then

    @staticmethod
    def one_turn(flags):
        return NAME in flags and rules.one_turn(flags[NAME])[1]

    def said(self, before, flags):
        """The user said the whole set FLAGS (BEFORE: the rules until now). One for a turn stands above the one of the battle, which comes back; everything else takes its place. The SAME colours and batches
        with `1 turn` do not stand above anything: he makes the 2消 of the battle one of this turn, and nothing comes back. (Else that key would do nothing there.) Nor does one stand above a 2消 that he said in
        another battle (`check`): that one ended with its battle."""
        battle = None if self.check else self.older if self.one_turn(before) else before.get(NAME)
        self.check = self.word = ''
        self.coins = self.coins and not self.fresh   # he says it for what stands there now, and nobody has seen that yet: 0 coins there are no sign (review 171, L2)
        self.older = battle if self.on and self.one_turn(flags) and battle is not None and not _same(battle, flags[NAME]) else None

    def stays(self, flags, over):
        """The rules of FLAGS that a wave step `next` leaves there: the 2消 of the battle, and never one for a turn (a wave ends with a move). OVER: the battle has ended. Nothing stays either while the frames
        show another battle and the user has not said 2消 for it."""
        value = self.older if self.one_turn(flags) else flags.get(NAME)
        return {NAME: value} if self.on and value is not None and not over and not self.check else {}

    def next(self, flags, over):
        """The rules with which the next wave begins."""
        stays, turn, other = self.stays(flags, over), self.one_turn(flags), over or bool(self.check)
        self.word = '' if other or turn and not stays else 'back' if turn else self.word   # (a turn that ends here without one below it: the client has the line of it, `ends`)
        self.coins = self.coins and not other   # else its first frame is one of another battle
        self.older, self.check, self.fresh = None, '', True
        return stays

    def played(self, flags, changed):
        """The rules after a move whose touch went out. CHANGED: the board is another one (True), it is the same (False), or nobody can say it (None). Only the first uses `1 turn` up."""
        self.word = 'kept' if self.on and self.one_turn(flags) else ''
        if not self.word or not changed:
            return flags
        older, self.older = self.older, None
        self.word, self.check = 'back' if older else 'over', self.check if older else ''
        return {name: older if name == NAME else value for name, value in flags.items() if name != NAME or older}

    def says(self, flags):
        """What a plan with FLAGS says about it, until the next move is judged or the user says another set: the key of a text in phone_texts.TURN, or ''. `kept`: nobody saw if the last move was played, and it
        still counts. `over`: the last move used it up. `back`: and the 2消 of the battle counts again. So nothing goes away and nothing comes back without a word."""
        return self.word if (self.word == 'kept') == self.one_turn(flags) else ''

    def look(self, frame, flags):
        """A frame of a stage. Why 2消 is to check now, or '': this battle has shown coins, and here the count is 0. A battle begins with 0 coins and the count never falls inside one, so this is another battle,
        and the service did not see the end of the one before (the last move was played by hand, the bar was folded). No other sign is clean: a boss with several HP bars and another picture for each of them has
        0 coins all the time (the owner's battles of 2026-12-26), so another enemy beside 0 coins says nothing. A battle in which no coin was seen gives no sign: 2消 stands on the bar."""
        if not self.on:
            return ''
        self.fresh = False
        if counter.collected(frame):
            self.coins = True
        elif self.coins and counter.begins(frame):
            self.coins = False
            if NAME in flags:
                self.check = 'the coin count was above 0 in this battle and is 0 now: another battle has begun'
                return self.check
        return ''
