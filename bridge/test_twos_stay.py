"""Work order 171 (issue #164): 2消 for the whole battle or for one turn (twos.py; PROTOCOL.md, "2消 for the battle or for one turn"). Over HTTP with the frames of test_bridge.py (made up: no recording, no
device). Most moves are the one that test_battle_over.Moves makes one time for its class, so they cost no search. The app is an app that knows both (`twos_stay`), but in the class Before."""
import itertools
from pathlib import Path
import re
import sys
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_battle_over as battle  # noqa: E402  (a session with a move that was just played)
import test_bridge as base  # noqa: E402
import core  # noqa: E402
import counter  # noqa: E402
import drag  # noqa: E402
import options  # noqa: E402
import phone_texts  # noqa: E402
import rules  # noqa: E402
import twos  # noqa: E402

frame, other, shot, MODES, TWO = base.frame, base.other_board, battle.shot, base.MODES, '--2-match'
TOTAL = {'--total-combos': '5+'}   # a rule about the enemy that the gallery board can meet
NEXT = dict(bars='one_a100', art=200)   # another enemy with a full bar
TURN = '2\u6d88: \u5fc3 (1 turn)'
SAYS = phone_texts.TURN


def line(flags):
    """The line of the rules for an app with `twos_stay`."""
    return options.line(flags, twos_stay=True)


def coins(number, percent=80, board=None, **look):
    return shot(percent, board, count=(0, number), **look)


def look(test, picture):
    """The answer for the planning picture PICTURE without a search: the service looks at the coins and at the move before it plans, and the refusal says which rules count too."""
    with patch.object(test.service.bridge.seam, 'plan', side_effect=core.Refusal('no_plan', 'no search in this test')):
        return test.app.plan(picture)


class Stay(battle.Moves):
    SWITCH = dict(twos_stay=True)

    def say(self, flags):
        """The tap on Use: the whole set FLAGS, with the version of the list that this app has."""
        answer = self.app.post('session/rules', dict(options=self.app.get('options?twos_stay')['options']['version'], flags=flags))
        if 'refused' not in answer:
            self.assertEqual((answer['flags'], answer['rules']), (flags, answer['rules_now']), answer)   # the app compares the set with the one that it sent
        return answer

    def counts(self, answer, flags, line, stays=None, ends=None, opened=False):
        """ANSWER says that the rules FLAGS count now, with their LINE; that a wave step `next` leaves STAYS there; and which rules it ends (ENDS, a line)."""
        self.assertEqual(answer['rules_now'], dict(line=line, open=opened, flags=flags, stays=stays or {}, ends=ends), answer)
        self.assertEqual(self.session.flags, flags)

    def step(self, step, **fields):
        return self.app.post('session/wave', dict(dict(step=step, mode='preview'), **fields))

    def judged(self, plan, picture=None, touch='sent'):
        """The answer for the still board after the move PLAN: by default another board and the same enemy with less HP. (A hidden HP bar: the service looks at some more pictures.)"""
        picture, answer = picture or (lambda: shot(60, other())), dict(settled=False)
        while not answer['settled']:
            self.clock.forward(2)
            answer = self.app.result(plan, picture(), touch=touch)
            self.assertTrue(answer['settled'] or answer['again_ms'], answer)
        return answer


class Battle(Stay):
    def test_the_whole_battle_over_three_waves(self):
        self.app.start()
        self.counts(self.say({TWO: 'w,h', **TOTAL}), {TWO: 'w,h', **TOTAL}, 'total 5+ \u00b7 2\u6d88: \u6c34\u5fc3', {TWO: 'w,h'}, 'total 5+')
        for wave in (2, 3, 4):   # each other rule goes at `Next wave`, 2消 stays
            stepped = self.step('next')
            self.assertEqual((stepped['wave'], stepped['flags']), (wave, {TWO: 'w,h'}), stepped)
            self.counts(stepped, {TWO: 'w,h'}, '2\u6d88: \u6c34\u5fc3', {TWO: 'w,h'})
            self.counts(self.say({TWO: 'w,h', '--shield-rule': 'keep_one'}), {TWO: 'w,h', '--shield-rule': 'keep_one'}, '2\u6d88: \u6c34\u5fc3 \u00b7 shield: keep 1+', {TWO: 'w,h'}, 'shield: keep 1+')
        plan = self.app.plan(shot())
        self.assertEqual([r['value'] for r in plan['rules'] if r['rule'] == TWO], ['w,h'], plan)   # what the solver got
        self.counts(plan, {TWO: 'w,h', '--shield-rule': 'keep_one'}, '2\u6d88: \u6c34\u5fc3 \u00b7 shield: keep 1+', {TWO: 'w,h'}, 'shield: keep 1+')

    def test_it_stays_after_played_moves(self):
        for flags, text in (({TWO: 'h'}, '2\u6d88: \u5fc3'), ({TWO: 'h,first'}, '2\u6d88 1st: \u5fc3')):
            self.counts(self.judged(self.moved(flags=flags)), flags, text, flags)

    def test_it_ends_with_the_battle(self):
        for flags in ({TWO: 'h'}, {TWO: 'h', **TOTAL}, {TWO: 'h,turn'}):
            with self.subTest(flags):
                plan = self.moved(flags=flags)
                type(self).screen = dict(victory=True)
                answer = [self.after(plan, picture) for picture in (battle.blank(), battle.dark(), battle.dark(2))][-1]
                self.assertTrue(answer['battle_over'], answer)
                self.assertEqual((answer['rules_now']['stays'], answer['rules_now']['ends']), ({}, line(flags)), answer)   # all of them end with the next step, and the app names them
                type(self).screen = {}
                self.counts(self.step('next'), {}, 'plain')
                self.assertEqual(self.session.twos.says({}), '')

    def test_it_ends_with_the_session_with_clear_and_with_another_one(self):
        self.app.start(flags={TWO: 'h'})
        self.counts(self.say({}), {}, 'plain')
        self.counts(self.step('next'), {}, 'plain')
        self.say({TWO: 'h'})
        self.counts(self.say({TWO: 'l'}), {TWO: 'l'}, '2\u6d88: \u5149', {TWO: 'l'})
        self.assertEqual(self.step('next')['flags'], {TWO: 'l'})
        self.app.start()
        self.assertEqual(self.app.post('session/rules', {})['rules_now'], dict(line='plain', open=False, flags={}, stays={}, ends=None))

    def test_the_rule_of_an_enemy_beside_it(self):
        """`Use rule` of the enemy read: a wave step `same` with the whole set of the app. 2消 stays beside it."""
        self.app.start(flags={TWO: 'h'})
        answer = self.step('same', flags={TWO: 'h', '--keep': 'd,first'})
        self.counts(answer, {TWO: 'h', '--keep': 'd,first'}, 'never 1st: \u6697 \u00b7 2\u6d88: \u5fc3', {TWO: 'h'}, 'never 1st: \u6697')
        self.assertEqual(self.step('next', flags=TOTAL)['flags'], TOTAL)   # a client that says the whole set of the next wave gets that set


class Pairs(Stay):
    """Issue #151 (review 168A, M1): two runes of a type that clears in twos in every batch cannot lie side by side on the board at rest after a move. When they do, the next plan asks."""
    ALL = 'w,f,g,l,d,h'

    def lines(self, answer):
        """(the lines of the plan ANSWER about such runes, the types of which two touch on its board)"""
        self.assertIn('plan', answer, answer)
        rows = answer['board']
        found = {rows[y][x] for y in range(5) for x in range(6) if (x < 5 and rows[y][x] == rows[y][x + 1]) or (y < 4 and rows[y][x] == rows[y + 1][x])}
        said = [w for w in answer['warnings'] if 'did not clear' in w]
        self.assertFalse(set(said) & set(answer['infos']), 'with the switch no Go the app waits for his eye')
        return said, found

    def test_the_board_at_rest_after_a_move(self):
        self.judged(self.moved(flags={TWO: self.ALL}))
        said, found = self.lines(self.app.plan(shot(60, other())))
        self.assertGreater(len(found), 1)
        self.assertEqual(said, [phone_texts.pairs_left(options.signs(found))])
        # the same plan with other rules of the wave, and with another board on the planning picture
        s, one = self.session, sorted(found)[0]
        asks = lambda flags, frame: self.service.bridge._pairs_left(s, flags, frame)   # noqa: E731
        here, there = s.plan['frame'], base.seam.decode(shot(60, base.other_board(2)))[1]
        self.assertEqual([asks({TWO: value}, here) for value in (self.ALL, f'{self.ALL},later', one, f'{one},turn')], [said, said, *[[phone_texts.pairs_left(options.signs(one))]] * 2])
        self.assertEqual([asks(flags, here) for flags in ({TWO: f'{self.ALL},first'}, {}, {TWO: ','.join(c for c in 'wfgldh' if c not in found) or 'h,first'})], [[], [], []])
        self.assertEqual(asks({TWO: self.ALL}, there), [])                              # a card, or a move by hand: nobody knows how that board came
        for value, line in ((f'{self.ALL},first', []), (one, [phone_texts.pairs_left(options.signs(one))])):   # what counted in the move
            s.rested = (value, s.rested[1])
            self.assertEqual(asks({TWO: self.ALL}, here), line, value)

    def test_a_move_that_nobody_judged(self):
        self.moved(flags={TWO: self.ALL})
        said, found = self.lines(self.app.plan(shot(60, other())))   # preview: the planning picture is the board after the move
        self.assertEqual(said, [phone_texts.pairs_left(options.signs(found))])

    def test_a_board_that_says_nothing(self):
        flags = {TWO: self.ALL}
        self.app.start(flags=flags)
        self.assertIsNone(self.session.rested)                                           # the first board of a session: nothing has cleared on it
        self.judged(self.moved(flags=flags))
        self.assertEqual(self.session.rested[0], self.ALL)
        self.assertEqual(self.step('same')['flags'], flags)
        self.assertEqual(self.session.rested[0], self.ALL)
        self.step('next')
        self.assertIsNone(self.session.rested)                                           # it can be the first board of another battle
        for touch, picture in (('uncertain', None), ('sent', lambda: shot(60))):       # nobody knows if the move was played; the board did not change
            self.judged(self.moved(flags=flags), picture, touch)
            self.assertIsNone(self.session.rested, touch)
        self.judged(self.moved(flags=TOTAL))
        self.assertIsNone(self.session.rested)
        plan = self.moved(flags=flags)
        self.session.move['plan'] = dict(self.session.move['plan'], call=dict(self.session.move['plan']['call'], overlay='grid'))
        self.judged(plan)
        self.assertIsNone(self.session.rested)                                           # under the green grid only the first batch clears

    def test_a_rune_with_a_mark_says_nothing(self):
        lines = 'Heart,Heart#,Fire,Fire+,Wood,Dark', 'Water*,Dark,Light,Wood,Wood%,Dark', 'Water*,Fire,Light,Fire,Dark,Wood', 'Heart,Water,Dark,Water,Heart,Light', 'Fire,Heart,Water,Dark,Light,Heart'
        text = chr(10).join(f'[TOS] BOARD_ROW{y}={line}' for y, line in enumerate(lines))
        plain = core.Bridge._rows(text, marked=False)
        self.assertEqual((plain[0], core.Bridge._rows(text)[0]), ('h?f?gd', 'hhffgd'))
        self.assertEqual(twos.pairs(plain, 'wfgldh'), ['d', 'l'])                        # one below the other counts too; frozen, shielded, sealed and no-entry runes do not
        self.assertEqual(twos.pairs(plain, 'wfgh'), [])


class Turn(Stay):
    def test_one_played_move(self):
        for mode in MODES:
            with self.subTest(mode):
                plan = self.moved(mode, {TWO: 'h,turn', **TOTAL})
                self.counts(self.app.post('session/rules', {}), {TWO: 'h,turn', **TOTAL}, f'total 5+ \u00b7 {TURN}', ends=f'total 5+ \u00b7 {TURN}')
                self.counts(self.judged(plan), TOTAL, 'total 5+', ends='total 5+')
                self.assertIn('2-match for one turn is used up', (self.session.folder / 'actions.log').read_text(encoding='utf-8'))
        plan = self.app.plan(shot(60, other()))   # and the solver does not get it any more
        self.assertNotIn(TWO, [r['rule'] for r in plan.get('rules', ())], plan)

    def test_nothing_goes_and_nothing_comes_back_without_a_word(self):
        """Each plan after the move that used the turn up says it, until the next judged move: also after `Next wave`, when that move ended the wave."""
        for older, word, step in ((None, 'over', 'same'), ('w', 'back', 'next')):
            with self.subTest(word):
                plan = self.moved(flags={TWO: 'h,turn'})
                self.session.twos.each[0].older = older
                self.judged(plan)
                self.assertEqual(self.step(step)['flags'], {TWO: older} if older else {})
                for _ in range(2):
                    plan = self.app.plan(shot(60, other()))
                    self.assertEqual([text for text in plan['warnings'] if text in SAYS.values()], [SAYS[word]], plan)
                self.assertEqual(plan['warnings'][0], SAYS[word], plan)
                self.assertTrue(self.app.confirm(plan['plan'], lambda: shot(60, other()))['go'])
                self.judged(plan['plan'], lambda: shot(40))
                self.assertEqual(self.session.twos.says(self.session.flags), '')
        self.app.start(flags={TWO: 'w'})
        self.counts(self.say({TWO: 'h,turn'}), {TWO: 'h,turn'}, TURN, {TWO: 'w'}, TURN)
        self.step('next')   # it ends the turn, and the one of the battle is there again
        self.assertEqual(self.session.twos.says({TWO: 'w'}), 'back')
        self.assertEqual(self.session.twos.says({TWO: 'h,turn'}), '')   # (a plan with rules of its own: the word is about another set)

    def test_the_older_one_of_the_battle_comes_back(self):
        for older, turn in (('w', 'w,h,turn'), ('w,h', 'h,first,turn'), ('w,h,first', 'w,h,turn'), ('l', 'h,turn')):
            with self.subTest(older, turn=turn):
                self.app.start()
                self.say({TWO: older})
                self.counts(self.say({TWO: turn, **TOTAL}), {TWO: turn, **TOTAL}, line({TWO: turn, **TOTAL}), {TWO: older}, line({TWO: turn, **TOTAL}))
                self.say({TWO: turn, '--shield-rule': 'keep_one'})   # Use with another rule beside the same marks
                move, self.session.twos = self.session.twos, None
                plan = self.moved(flags={TWO: turn, '--shield-rule': 'keep_one'})
                self.session.twos = move
                self.counts(self.judged(plan), {TWO: older, '--shield-rule': 'keep_one'}, line({TWO: older, '--shield-rule': 'keep_one'}), {TWO: older}, 'shield: keep 1+')

    def test_the_same_2_match_with_1_turn_is_a_correction(self):
        """He marked the battle and meant one turn: with nothing but the key `1 turn` more the older one is not `another one that he had before`, so nothing comes back."""
        self.app.start()
        for flags in ({TWO: 'w,h'}, {TWO: 'w,h,turn'}, {TWO: 'w,h,turn', **TOTAL}):
            self.say(flags)
        self.assertIsNone(self.session.twos.each[0].older)
        self.assertEqual(self.app.post('session/rules', {})['rules_now']['stays'], {})
        self.say({TWO: 'w,h'})   # and back
        self.assertEqual(self.app.post('session/rules', {})['rules_now']['stays'], {TWO: 'w,h'})

    def test_next_wave_ends_it(self):
        """A wave ends with a move, so an open `1 turn` of the wave before was used by a move that the service did not see."""
        self.app.start(flags={TWO: 'h,turn'})
        self.assertEqual(self.step('next')['flags'], {})
        self.say({TWO: 'w'})
        self.say({TWO: 'h,turn'})
        self.counts(self.step('next'), {TWO: 'w'}, '2\u6d88: \u6c34', {TWO: 'w'})
        self.counts(self.step('next', flags={TWO: 'h,turn'}), {TWO: 'h,turn'}, TURN, ends=TURN)   # a step that names the rules: exactly those count, and the older one is not below them (review 171, P8)

    def test_clear_and_another_one_leave_nothing_below(self):
        self.app.start()
        for last, stays in (({}, {}), ({TWO: 'l'}, {TWO: 'l'}), (TOTAL, {})):
            self.say({TWO: 'w'})
            self.say({TWO: 'h,turn'})
            self.say(last)
            self.assertEqual(self.step('next')['flags'], stays, last)

    def test_what_does_not_use_it_up(self):
        """A refused plan, a plan without Go, Re-plan, a Go that the check refuses, a Go without a touch."""
        self.app.start(flags={TWO: 'h,turn'})
        still = lambda answer: self.counts(answer, {TWO: 'h,turn'}, TURN, ends=TURN)   # noqa: E731
        refused = self.app.plan(frame(bars=None, arena=False, board=base.np.zeros_like(base.PLAIN)))
        self.assertIn('refused', refused)
        still(refused)
        first = self.app.plan(shot())
        still(first)
        second = self.app.plan(frame=first['frame_ids'][0], exclude=[first['plan']])
        self.assertIn('plan', second, second)
        still(second)
        refused = self.app.confirm(second['plan'], lambda: shot(80, other()))   # the board is another one
        self.assertIn('refused', refused)
        still(refused)
        plan = self.app.plan(shot())
        self.assertTrue(self.app.confirm(plan['plan'], shot)['go'])
        still(self.app.result(plan['plan'], None, touch='not_sent'))
        self.assertFalse(set(SAYS.values()) & set(self.app.plan(shot())['warnings']))   # nothing was played, and everybody knows it

    def test_nobody_knows_if_the_move_was_played(self):
        """The board is the same, or a dialog covers runes and the HP bar (its pixels are another board, and that proves nothing): 2消 stays, and the next plan says so."""
        dialog, covered = dict(dialog=['x']), lambda: frame(other(), bars=None)
        for touch, picture, screen in (('sent', lambda: shot(80), {}), ('uncertain', lambda: shot(80), {}), ('sent', covered, dialog), ('uncertain', covered, dialog), ('uncertain', lambda: shot(60, other()), dialog)):
            with self.subTest(touch, screen=screen):
                plan = self.moved(flags={TWO: 'h,turn'})
                type(self).screen = screen
                self.counts(self.judged(plan, picture, touch), {TWO: 'h,turn'}, TURN, ends=TURN)
                type(self).screen = {}
                self.step('same')
                self.assertEqual(self.session.twos.says(self.session.flags), 'kept')
        self.assertEqual(self.app.plan(shot())['warnings'][0], SAYS['kept'])   # (the dialog is closed)
        self.counts(self.judged(self.moved(flags={TWO: 'h,turn'}), touch='uncertain'), {}, 'plain')   # another board on a battle screen: a move was played

    def test_a_wave_step_in_the_place_of_the_result(self):
        plan = self.moved(flags={TWO: 'h,turn'})
        self.counts(self.step('same'), {TWO: 'h,turn'}, TURN, ends=TURN)
        self.assertEqual(self.app.result(plan, shot(60, other()))['refused']['code'], 'plan_gone')
        self.assertEqual(self.session.twos.says(self.session.flags), 'kept')
        self.say({TWO: 'h,turn'})   # he looked at it
        self.assertEqual(self.session.twos.says(self.session.flags), '')

    def test_a_planning_picture_in_the_place_of_the_result(self):
        for picture, flags in ((lambda: shot(60, other()), {}), (lambda: shot(80), {TWO: 'h,turn'}), (lambda: frame(other(), bars=None), {TWO: 'h,turn'})):   # (the last one: no enemy HP bar, so no battle screen)
            self.moved(flags={TWO: 'h,turn'})
            look(self, picture())
            self.assertEqual(self.session.flags, flags)

    def test_a_lost_answer_of_the_result(self):
        """The service judged the move, and the answer did not arrive. The app asks again and gets `plan_gone`: that refusal has the set that counts now."""
        plan = self.moved(flags={TWO: 'h,turn', **TOTAL})
        self.judged(plan)
        again = self.app.result(plan, shot(60, other(), art=46))
        self.assertEqual(again['refused']['code'], 'plan_gone')
        self.assertEqual(again['rules_now']['flags'], TOTAL)

    def test_auto(self):
        """The hold for the first live use stays: auto does not play the turn of 2消. The next one is planned without it."""
        self.app.start(mode='auto-wave', flags={TWO: 'h,turn'})
        self.step('same', mode='auto-wave', icon_read='unknown')
        held = self.app.plan(shot())
        self.assertEqual((held['first_live_kind'], held['auto']['may_continue'], held['auto']['code'], held['auto']['phone']),
                         ('two_match', False, 'first_live_kind', 'Auto does not play with 2\u6d88 yet. Tap Plan, look at the path, then tap Go.'), held)
        self.assertEqual(self.app.confirm(held['plan'], shot)['refused']['code'], 'auto_stopped')
        self.counts(self.step('same'), {TWO: 'h,turn'}, TURN, ends=TURN)
        self.judged(self.moved(flags={TWO: 'h,turn'}))
        self.step('same', mode='auto-wave', icon_read='unknown')
        plan = self.app.plan(shot(60, other()))
        self.assertEqual((plan.get('first_live_kind'), plan['auto']['may_continue'], [r for r in plan['rules'] if r['rule'] == TWO]), (None, True, []), plan)


class AnotherBattle(Stay):
    """The service did not see the end of the battle: the last move was played by hand, the bar was folded. The coin count says it."""
    def test_the_count_of_coins(self):
        for number, begins in ((0, True), (4, False), (6, False), (8, False), (9, False), (15, False), (40, False), (400, False), (20500, False)):
            for sky in (45, 230):
                self.assertIs(counter.begins(drag.raw_frame(coins(number, sky=sky))), begins, number)
        for rows, begins in ((1, True), (3, False)):   # the hole of a 0 has 10 rows. On the recorded frames no other digit has a hole of more than 7, and these made-up 6 and 9 have a smaller one
            digit = drag.raw_frame(coins(0)).copy()
            digit[112:112 + rows, 101:110] = 40, 215, 250
            self.assertIs(counter.begins(digit), begins, rows)
        for blind in (drag.raw_frame(shot()), drag.raw_frame(shot(arena=True)), base.np.full((1170, 540, 3), 255, base.np.uint8)):
            self.assertIs(counter.begins(blind), False)

    def test_2_match_is_to_check(self):
        for mode, turn in itertools.product(MODES, ('', ',turn')):
            with self.subTest(mode, turn=turn):
                flags, text = {TWO: 'h' + turn}, TURN if turn else '2\u6d88: \u5fc3'
                self.app.start(mode=mode, flags=flags)
                self.step('same', mode=mode, icon_read='unknown')
                look(self, coins(120))
                self.assertFalse(self._open())
                self.step('same', mode=mode, icon_read='unknown')
                answer = self.app.plan(coins(0))
                self.counts(answer, flags, text, opened=True, ends=text)
                if mode == 'auto-wave':
                    self.assertEqual((answer['refused']['code'], answer['auto']['may_continue']), ('rules_check', False), answer)
                    self.assertIn('another battle has begun', answer['refused']['text'])
                    self.assertEqual((answer['refused']['phone'], answer['auto']['phone']), (phone_texts.OTHER_BATTLE,) * 2, answer)
                else:
                    self.assertEqual(answer['warnings'][0], f'rules to check ({text}): another battle has begun: check 2\u6d88', answer)
                self.assertTrue(self._open())
                self.step('same', mode=mode, icon_read='unknown')   # no answer to it
                self.assertTrue(self._open())
                self.counts(self.say(flags), flags, text, {} if turn else flags, text if turn else None)   # the same set again: it counts in this battle too
                look(self, coins(0))
                self.assertFalse(self._open())   # one time

    def _open(self):
        return self.app.post('session/rules', {})['rules_now']['open']

    def test_the_step_to_the_next_wave(self):
        """After the sign the step `next` is the one to another battle. Without a sign nobody knows it: 2消 is there, and the first picture of the new battle opens the question."""
        self.app.start(flags={TWO: 'h'})
        look(self, coins(120))
        look(self, coins(0))
        self.counts(self.step('next'), {}, 'plain')
        self.say({TWO: 'h'})
        look(self, coins(75))
        self.assertEqual(self.step('next')['flags'], {TWO: 'h'})
        self.counts(look(self, coins(0, **{k: v for k, v in NEXT.items() if k != 'bars'})), {TWO: 'h'}, '2\u6d88: \u5fc3', ends='2\u6d88: \u5fc3', opened=True)

    def test_the_one_of_the_battle_before_does_not_come_back(self):
        """He says 2消 for one turn in the new battle. The older one was said for the battle that ended, so it is not below it."""
        for before in (({TWO: 'w'},), ({TWO: 'w'}, {TWO: 'h,turn'})):
            self.app.start()
            for flags in before:
                self.say(flags)
            look(self, coins(120))
            look(self, coins(0))
            self.assertTrue(self._open())
            self.counts(self.say({TWO: 'h,turn'}), {TWO: 'h,turn'}, TURN, ends=TURN)

    def test_the_turn_is_played_before_he_looks_at_it(self):
        """The move uses the turn up. The older one was said for the battle before, so the question stays open for it, and without an older one nothing is left to ask (review 171, P17)."""
        for older, left, text in (('w', {TWO: 'w'}, '2\u6d88: \u6c34'), (None, {}, 'plain')):
            plan = self.moved(flags={TWO: 'h,turn'})
            two = self.session.twos.each[0]
            two.older, two.check = older, 'another battle has begun'
            self.counts(self.judged(plan), left, text, ends=text if older else None, opened=bool(older))

    def test_a_set_after_the_step_and_before_a_picture(self):
        """The service did not see the end of the battle. In the new one he taps Next wave, marks 2消 and taps Use: that set is for what stands there now, so its 0 coins are no sign (review 171, L2)."""
        for seen, opened in ((False, False), (True, True)):   # with a picture of the wave between the two the set can be one of that battle, and the fall after it is the sign
            self.app.start(flags={TWO: 'w'})
            look(self, coins(120))
            self.step('next')
            if seen:
                look(self, coins(125))
            self.say({TWO: 'h'})
            look(self, coins(0))
            self.assertIs(self._open(), opened)

    def test_such_a_set_hides_no_later_sign(self):
        """He says a set after the step and then ends that battle by hand, without one more picture. The next step is the one to another battle, and its first picture brings the question (review 171, L8)."""
        self.app.start(flags={TWO: 'w'})
        look(self, coins(120))
        self.step('next')
        self.say({TWO: 'h'})
        self.assertEqual(self.step('next')['flags'], {TWO: 'h'})
        look(self, coins(0))
        self.assertTrue(self._open())

    def test_a_step_that_names_the_rules_of_a_new_battle(self):
        """The service saw the end of the battle, and the step has the whole set: the 0 coins of the first picture are no sign."""
        plan = self.moved(flags={TWO: 'w'})
        for one in self.session.twos.each:
            one.coins = True
        type(self).screen = dict(victory=True)
        self.assertTrue([self.after(plan, picture) for picture in (battle.blank(), battle.dark(), battle.dark(2))][-1]['battle_over'])
        type(self).screen = {}
        self.step('next', flags={TWO: 'h'})
        look(self, coins(0))
        self.assertFalse(self._open())

    def test_no_question_for_nothing(self):
        """Inside one battle: 0 coins all the time (a boss with several HP bars, the owner's battles of 2026-12-26), coins that grow, a count that nobody can read, the arena, a wave without 2消."""
        for name, flags, pictures in (
                ('0 coins and another picture of the boss', {TWO: 'h'}, [coins(0), coins(0, art=200)]), ('coins that grow', {TWO: 'h'}, [coins(0), coins(15), coins(120)]),
                ('no count on the second picture', {TWO: 'h'}, [coins(120), shot()]), ('the arena', {TWO: 'h'}, [coins(120), coins(0, arena=True)]), ('no 2消', {}, [coins(120), coins(0)])):
            with self.subTest(name):
                self.app.start(flags=flags)
                for picture in pictures:
                    look(self, picture)
                    self.assertFalse(self._open(), name)
                    self.step('same')
                self.assertEqual(self.step('next')['flags'], flags)

    def test_the_picture_after_a_move(self):
        """The coins of the enemy that died come with the judged picture, and the next planning picture shows another battle."""
        self.judged(self.moved(flags={TWO: 'h'}), lambda: coins(15, 60, other()))
        self.assertTrue(self.session.twos.each[0].coins)
        self.step('same')
        look(self, coins(0))
        self.assertTrue(self._open())


class Before(battle.Moves):
    """An app that does not say `twos_stay` (each one from before this order): nothing changed for it."""
    def test_one_wave(self):
        self.app.start()
        answer = self.app.rules({TWO: 'h,later'})   # its list has `not 1st`
        self.assertEqual((answer['flags'], answer['rules_now']), ({TWO: 'h,later'}, dict(line='2\u6d88 later: \u5fc3', open=False)), answer)
        self.assertEqual(self.app.post('session/wave', dict(step='next'))['flags'], {})
        plan = self.moved(flags={TWO: 'h'})
        self.clock.forward(2)
        self.app.result(plan, shot(60, other()))
        self.clock.forward(2)
        self.assertEqual(self.app.result(plan, shot(60, other()))['rules_now'], dict(line='2\u6d88: \u5fc3', open=False))
        for picture in (coins(120), coins(0)):
            look(self, picture)
        self.assertFalse(self.app.rules()['rules_now']['open'])

    def test_one_turn_is_refused(self):
        self.app.start()
        self.assertEqual(self.app.rules({TWO: 'h,turn'})['refused']['code'], 'rules_refused')
        for call, body in (('session/wave', dict(step='same', flags={TWO: 'h,turn'})), ('session/start', dict(mode='preview', flags={TWO: 'h,turn'})), ('session/start', dict(mode='preview', twos_stay=1))):
            with self.assertRaisesRegex(ValueError, '^400'):
                self.app.post(call, body)


class Lists(unittest.TestCase):
    def test_the_two_lists(self):
        old, new = (options.listing('full', ['1-28'], twos_stay=stay) for stay in (False, True))
        rows = [{r['id']: r for r in one['wave']} for one in (old, new)]
        self.assertEqual([[c['value'] for c in r[TWO]['choices']] for r in rows], [[*'wfgldh', 'first', 'later'], [*'wfgldh', 'first', 'turn']])
        self.assertEqual([c['label'] for c in rows[1][TWO]['choices']][-2:], ['1st only', '1 turn'])
        self.assertEqual({name for name in rows[0] if rows[0][name] != rows[1][name]}, {TWO})   # nothing else is another one
        self.assertNotEqual(old['version'], new['version'])
        for one in (old, new):
            self.assertEqual(sum(len(options.keys(r)) for r in one['wave']), 12)   # the room of the app: 12 lines, 8 keys in a line
            self.assertLessEqual(max(len(labels) for r in one['wave'] for _, labels in options.keys(r)), 8)

    def test_what_a_set_can_be(self):
        for value in ('h', 'w,h', 'h,first', 'h,turn', 'w,f,g,l,d,h,first,turn'):
            self.assertEqual(options.check({TWO: value}, twos_stay=True), {TWO: value})
            self.assertEqual(rules.typed({TWO: value}), {TWO: ','.join(v for v in value.split(',') if len(v) == 1), **({'--2-match-when': 'first'} if 'first' in value else {})})   # nothing of `turn` goes to spin.sh
        for value, words in (('turn', 'Mark the colours too'), ('first,turn', 'Mark the colours too'), ('h,later', ''), ('h,turn,first', '')):
            with self.assertRaises(options.NotTaken) as refused:
                options.check({TWO: value}, twos_stay=True)
            self.assertIn(words, refused.exception.text)
        self.assertEqual(rules.check_flags({TWO: 'h,turn', '--2-match-when': 'first'}), {TWO: 'h,first,turn'})
        with self.assertRaises(options.NotTaken):
            options.check({TWO: 'h,turn', '--l-groups': '1'}, twos_stay=True)

    def test_the_line_always_names_2_match_and_the_shield_rule(self):
        """Issue #151, L2: `+N` hid 2消. The other rules give way first; the two alone can make the line longer than 40 letters, and never longer than 54."""
        room, longest = options._room, 0
        colours = [','.join(some) for n in range(1, 7) for some in itertools.combinations('wfgldh', n)]
        others = ({}, TOTAL, {'--first-combos': '8+', '--keep': 'w,f', '--clear-all': 'l,d,h', '--move-time-ms': '1500', '--overlay': 'grid'})
        for two, when, turn, shield, more in itertools.product(colours, ('', ',first', ',later'), ('', ',turn'), (None, 'clear_all', 'keep_one', 'clear_none'), others):
            flags = {**more, TWO: two + when + turn, **({'--shield-rule': shield} if shield else {})}
            text, named = line(flags), [options.parts({name: flags[name]})[0] for name in options.ALWAYS if name in flags]
            rest = re.search(r'(?: \u00b7)? \+(\d+)$', text)
            shown = (text[:rest.start()] if rest else text).split(options.JOIN)
            for name in named:
                self.assertIn(name, shown)
            self.assertEqual(turn != '', '(1 turn)' in text)
            self.assertEqual(len(shown) + int(rest[1] if rest else 0), len(options.parts(flags)))   # each rule is named or counted
            if room(text) > options.LINE:   # only the two, and the count of the rest
                self.assertEqual(shown, named)
            longest = max(longest, room(text))
            if not turn:   # the app of before cuts a line at 40 characters: its line is not longer, and the shield rule is whole in it
                before = options.line(flags)
                self.assertLessEqual(max(room(before), len(before)), options.LINE, before)
                self.assertIn(options.line({'--shield-rule': shield}) if shield else '', before)
        self.assertEqual(longest, 54)   # (52 without `not 1st`, which the panel does not have beside `1 turn`)
        self.assertEqual(line({TWO: 'w,f,g,l,h,first,turn', '--shield-rule': 'clear_none', **TOTAL}), '2\u6d88 1st: \u6c34\u706b\u6728\u5149\u5fc3 (1 turn) \u00b7 shield: clear none +1')
        self.assertEqual(line({TWO: 'w,f,first,turn'}), '2\u6d88 1st: \u6c34\u706b (1 turn)')


class Memory(unittest.TestCase):
    def test_an_app_that_does_not_know_it(self):
        off = twos.Twos(False)
        off.said({TWO: 'w'}, {TWO: 'h,turn'})
        self.assertEqual((off.stays({TWO: 'w'}, False), off.next({TWO: 'w'}, False), off.played({TWO: 'h,turn'}, True), off.look(coins(5000), {}), off.coins), ({}, {}, {TWO: 'h,turn'}, '', False))

    def test_the_order_of_the_rules_stays(self):
        one = twos.Twos(True)
        one.said({TWO: 'w'}, {TWO: 'h,turn'})
        self.assertEqual(list(one.played({'--keep': 'f', TWO: 'h,turn', '--shield-rule': 'keep_one'}, True).items()), [('--keep', 'f'), (TWO, 'w'), ('--shield-rule', 'keep_one')])

    def test_the_words(self):
        for text in (SAYS['kept'], SAYS['over'], SAYS['back'], phone_texts.OTHER_BATTLE):   # (those of 轉化 and of both: test_turned_row.py)
            self.assertLessEqual(len(text), 90)
            self.assertNotIn('--', text)
            self.assertIn('2\u6d88', text)


if __name__ == '__main__':
    unittest.main()
