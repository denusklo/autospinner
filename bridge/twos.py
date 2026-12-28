"""Work order 171 (issue #164): how long 2消 (`--2-match`, the runes that clear in twos) counts. The owner: "sometimes the 2消 is a team skill so it should stay whole battle but sometimes it is only for one
wave [...] for once round (一回合)".

  * without the key `1 turn`: for the BATTLE. It stays after the wave step `next`, where each other rule goes away. It goes away when the battle ends, in a new session, and when the user says another set.
  * with `1 turn` (`w,f,turn`): for ONE played move. A 2消 of the battle that stood there before comes back after it.

Work order 173 (issue #167): 轉化 (`--convert=start:N`, the first N touched runes turn) is the work of the team or of a card in the same way ("might got other card that is use for 1 回合"), so it has the same key
and the same memory (`Turned`). Both can be set together, and each one has its own `1 turn`. `Team` holds the two: core.py asks nothing else here.

This module is the memory of one session for that, beside `Session.flags`, which always holds the rules that count NOW. It reads no picture but the coin count and plans nothing.

Only for an app that says at the session start that it knows both (`twos_stay`, PROTOCOL.md "2消 for the battle or for one turn"; for 轉化 also `turned_runes`): the service changes the rules by itself here, so such
an app must take the set from each answer (`rules_now.flags`). For each other client the two are rules of one wave, as before, and nothing of this module changes an answer.
"""
import counter
import rules


def pairs(rows, letters):
    """The colours of LETTERS of which two runes touch in a row or a column of the board ROWS (five texts of six letters), in the order of LETTERS sorted (issue #151: core.Bridge._pairs_left)."""
    lines = [*rows, *map(''.join, zip(*rows))]
    return [c for c in sorted(letters) if any(c * 2 in line for line in lines)]


class Twos:
    """The memory for 2消."""
    name, sign = '--2-match', '2\u6d88'

    def __init__(self, on):
        self.on = on          # the app knows the two (`twos_stay`)
        self.older = None     # the 2消 of the battle below one for a turn
        self.coins = False    # a frame of this battle has shown more than 0 coins
        self.check = ''       # why 2消 is to check: it was said in another battle than the one that the frames show now
        self.word = ''        # what the next plans say about 2消 for one turn (`says`)
        self.fresh = False    # the step `next` was made, and no picture came since then
        self.here = False     # he said the set after that step and before a picture: it is for what stands there now

    @staticmethod
    def same(one, two):
        """True when the two values say the same colours in the same batches, for the battle or for one turn."""
        (a, first), (b, second) = rules.twos(one), rules.twos(two)
        return first == second and set(rules.members(a)) == set(rules.members(b))

    @classmethod
    def one_turn(cls, flags):
        return cls.name in flags and rules.one_turn(flags[cls.name])[1]

    def said(self, before, flags):
        """The user said the whole set FLAGS (BEFORE: the rules until now). One for a turn stands above the one of the battle, which comes back; everything else takes its place. The SAME colours and batches
        with `1 turn` do not stand above anything: he makes the 2消 of the battle one of this turn, and nothing comes back. (Else that key would do nothing there.) Nor does one stand above a 2消 that he said in
        another battle (`check`): that one ended with its battle."""
        battle = None if self.check else self.older if self.one_turn(before) else before.get(self.name)
        self.check = self.word = ''
        self.here = self.fresh   # nobody has seen yet what stands there now: a first picture without coins is no sign (review 171, L2). The next step `next` ends that (L8)
        self.older = battle if self.on and self.one_turn(flags) and battle is not None and not self.same(battle, flags[self.name]) else None

    def stays(self, flags, over):
        """The rules of FLAGS that a wave step `next` leaves there: the 2消 of the battle, and never one for a turn (a wave ends with a move). OVER: the battle has ended. Nothing stays either while the frames
        show another battle and the user has not said 2消 for it."""
        value = self.older if self.one_turn(flags) else flags.get(self.name)
        return {self.name: value} if self.on and value is not None and not over and not self.check else {}

    def next(self, flags, over):
        """The rules with which the next wave begins."""
        stays, turn, other = self.stays(flags, over), self.one_turn(flags), over or bool(self.check)
        self.word = '' if other or turn and not stays else 'back' if turn else self.word   # (a turn that ends here without one below it: the client has the line of it, `ends`)
        self.coins = self.coins and not other   # else its first frame is one of another battle
        self.older, self.check, self.fresh, self.here = None, '', True, False
        return stays

    def played(self, flags, changed):
        """The rules after a move whose touch went out. CHANGED: the board is another one (True), it is the same (False), or nobody can say it (None). Only the first uses `1 turn` up."""
        self.word = 'kept' if self.on and self.one_turn(flags) else ''
        if not self.word or not changed:
            return flags
        older, self.older = self.older, None
        self.word, self.check = 'back' if older else 'over', self.check if older else ''
        return {name: older if name == self.name else value for name, value in flags.items() if name != self.name or older}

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
        here, self.here, self.fresh = self.here, False, False
        if counter.collected(frame):
            self.coins = True
        elif self.coins and counter.begins(frame):
            self.coins = False
            if self.name in flags and not here:
                self.check = 'the coin count was above 0 in this battle and is 0 now: another battle has begun'
                return self.check
        return ''


class Turned(Twos):
    """The memory for 轉化 (work order 173): what stands above for 2消 is true for it. ON: the app has the row (`turned_runes`)."""
    name, sign = '--convert', '\u8f49\u5316'

    @staticmethod
    def same(one, two):
        """True when the two values say the same number."""
        return rules.one_turn(one)[0] == rules.one_turn(two)[0]


class Team:
    """The memory of a session for the two rules about the team. Each one has its own; the coin count is a sign for both. TWOS_STAY, TURNED_RUNES, LONG_LIST: what the app said at the session start."""
    def __init__(self, twos_stay=False, turned_runes=False, long_list=False):
        self.asks = dict(twos_stay=twos_stay, turned_runes=turned_runes, long_list=long_list)   # as options.listing, options.check and options.line take it
        self.on = twos_stay
        self.each = Twos(twos_stay), Turned(turned_runes)

    @property
    def check(self):
        return next((one.check for one in self.each if one.check), '')

    def named(self, flags):
        """The signs of the rules of FLAGS that are to check: '2消', '轉化', or both."""
        return ' and '.join(one.sign for one in self.each if one.check and one.name in flags)

    def refuses(self, flags):
        """Why FLAGS cannot count in this session, or None: a rule for one `turn` in a session whose app does not know it. The service could not take it away without a word."""
        return next((f'flags: {one.name} for one `turn` is only for a session that began with {word}' for one, word in zip(self.each, self.asks) if one.one_turn(flags) and not one.on), None)

    def said(self, before, flags):
        for one in self.each:
            one.said(before, flags)

    def stays(self, flags, over):
        return {name: value for one in self.each for name, value in one.stays(flags, over).items()}

    def next(self, flags, over):
        return {name: value for one in self.each for name, value in one.next(flags, over).items()}

    def played(self, flags, changed):
        """The rules after a move, and FLAGS itself when it used nothing up."""
        for one in self.each:
            flags = one.played(flags, changed)
        return flags

    def says(self, flags):
        """The key of a text in phone_texts.TURN, or '': the word of 2消, and behind a `+` the one of 轉化."""
        two, turned = (one.says(flags) for one in self.each)
        return f'{two}+{turned}' if turned else two

    def look(self, frame, flags):
        return max([one.look(frame, flags) for one in self.each], key=len)   # (each one keeps its own count of the coins, so each one looks)
