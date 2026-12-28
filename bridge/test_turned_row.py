"""Work order 173 (issue #167): the row `First runes turn (轉化)` of the panel: ONE number with the keys for less and more, and the key `1 turn` (options.py, twos.Turned; PROTOCOL.md, "轉化 in the panel"). Who gets the
row, what a set can be, the line on the bar, and how long the rule counts, over HTTP with the frames of test_bridge.py (made up: no recording, no device). Most moves are the one that test_battle_over.Moves makes one
time for its class, so they cost no search. The plans with turned runes: test_turned.py. The memory for 2消, which is the pattern: test_twos_stay.py."""
import itertools
import json
from pathlib import Path
import random
import re
import sys
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_battle_over as battle  # noqa: E402  (a session with a move that was just played)
import test_bridge as base  # noqa: E402
import test_twos_stay as pattern  # noqa: E402  (the same for 2消)
import options  # noqa: E402
import phone_texts  # noqa: E402
import rules  # noqa: E402
import server  # noqa: E402
import twos  # noqa: E402

TWO, CONVERT, TOTAL, KNOWS, SAYS = '--2-match', '--convert', {'--total-combos': '5+'}, dict(twos_stay=True, turned_runes=True), phone_texts.TURN
LIST = 'options?twos_stay&turned_runes'
shot, frame, other, coins, look = pattern.shot, pattern.frame, pattern.other, pattern.coins, pattern.look
ROW = options.row(CONVERT)
FIVE, TURN = '\u8f49\u5316 5', '\u8f49\u5316 5 (1 turn)'


def line(flags):
    return options.line(flags, **KNOWS)


class Row(pattern.Stay):
    SWITCH = KNOWS

    def say(self, flags):
        answer = self.app.post('session/rules', dict(options=self.app.get(LIST)['options']['version'], flags=flags))
        if 'refused' not in answer:
            self.assertEqual((answer['flags'], answer['rules']), (flags, answer['rules_now']), answer)
        return answer

    def now(self):
        return self.app.post('session/rules', {})['rules_now']


class Battle(Row):
    def test_the_whole_battle_over_three_waves(self):
        self.app.start()
        self.counts(self.say({CONVERT: 'start:5', **TOTAL}), {CONVERT: 'start:5', **TOTAL}, f'total 5+ \u00b7 {FIVE}', {CONVERT: 'start:5'}, 'total 5+')
        for wave in (2, 3):   # each other rule goes at `Next wave`
            stepped = self.step('next')
            self.assertEqual((stepped['wave'], stepped['flags']), (wave, {CONVERT: 'start:5'}), stepped)
            self.counts(stepped, {CONVERT: 'start:5'}, FIVE, {CONVERT: 'start:5'})
            self.say({CONVERT: 'start:5', '--shield-rule': 'keep_one'})
        self.say({TWO: 'w', CONVERT: 'start:5', **TOTAL})   # both of the team stay
        self.counts(self.step('next'), {TWO: 'w', CONVERT: 'start:5'}, f'2\u6d88: \u6c34 \u00b7 {FIVE}', {TWO: 'w', CONVERT: 'start:5'})
        self.say({CONVERT: 'start:5'})
        plan = self.app.plan(shot())
        self.assertEqual([r['value'] for r in plan['rules'] if r['rule'] == CONVERT], ['start:5'], plan)   # what the solver got
        self.assertEqual((plan['rules_now']['line'], plan['first_live_kind'].split('+')[0]), (FIVE, 'turned_runes'), plan)

    def test_it_stays_after_played_moves_and_ends_with_the_battle(self):
        self.counts(self.judged(self.moved(flags={CONVERT: 'start:12'})), {CONVERT: 'start:12'}, '\u8f49\u5316 12', {CONVERT: 'start:12'})
        for flags in ({CONVERT: 'start:5'}, {CONVERT: 'start:5,turn'}, {TWO: 'h', CONVERT: 'start:5', **TOTAL}):
            with self.subTest(flags):
                plan = self.moved(flags=flags)
                type(self).screen = dict(victory=True)
                answer = [self.after(plan, picture) for picture in (battle.blank(), battle.dark(), battle.dark(2))][-1]
                self.assertTrue(answer['battle_over'], answer)
                self.assertEqual((answer['rules_now']['stays'], answer['rules_now']['ends']), ({}, line(flags)), answer)
                type(self).screen = {}
                self.counts(self.step('next'), {}, 'plain')

    def test_a_new_session_another_number_and_no_mark(self):
        self.app.start(flags={CONVERT: 'start:5'})
        self.counts(self.say({CONVERT: 'start:6'}), {CONVERT: 'start:6'}, '\u8f49\u5316 6', {CONVERT: 'start:6'})
        self.counts(self.say({}), {}, 'plain')   # a number without a mark is not in the set: the panel sends none
        self.assertEqual(self.step('next')['flags'], {})
        self.say({CONVERT: 'start:6'})
        self.app.start()
        self.assertEqual(self.now(), dict(line='plain', open=False, flags={}, stays={}, ends=None))


class Turn(Row):
    def test_one_played_move(self):
        for mode in base.MODES:
            with self.subTest(mode):
                plan = self.moved(mode, {CONVERT: 'start:5,turn', **TOTAL})
                self.assertEqual(self.now(), dict(line=f'total 5+ \u00b7 {TURN}', open=False, flags={CONVERT: 'start:5,turn', **TOTAL}, stays={}, ends=f'total 5+ \u00b7 {TURN}'))
                self.counts(self.judged(plan), TOTAL, 'total 5+', ends='total 5+')
                self.assertIn('| convert for one turn is used up |', (self.session.folder / 'actions.log').read_text(encoding='utf-8'))
        for _ in range(2):   # each plan until the next judged move says it, and the solver does not get the rule any more
            plan = self.app.plan(shot(60, other()))
        self.assertNotIn(CONVERT, [r['rule'] for r in plan.get('rules', ())], plan)

    def test_what_the_next_path_says(self):
        for flags, older, word in (({CONVERT: 'start:5,turn'}, None, '+over'), ({CONVERT: 'start:5,turn'}, 'start:10', '+back'), ({TWO: 'h,turn', CONVERT: 'start:5,turn'}, None, 'over+over')):
            with self.subTest(word):
                plan = self.moved(flags=flags)
                self.session.twos.each[1].older = older
                self.counts(self.judged(plan), {CONVERT: older} if older else {}, '\u8f49\u5316 10' if older else 'plain', {CONVERT: older} if older else {})
                self.step('same')
                plan = self.app.plan(shot(60, other()))
                self.assertEqual([text for text in plan['warnings'] if text in SAYS.values()], [SAYS[word]], plan)
                self.assertEqual(plan['warnings'][0], SAYS[word])

    def test_the_older_one_of_the_battle_comes_back(self):
        self.app.start()
        self.say({CONVERT: 'start:10'})
        self.counts(self.say({CONVERT: 'start:5,turn'}), {CONVERT: 'start:5,turn'}, TURN, {CONVERT: 'start:10'}, TURN)
        memory, self.session.twos = self.session.twos, None
        plan = self.moved(flags={CONVERT: 'start:5,turn', '--shield-rule': 'keep_one'})
        self.session.twos = memory
        self.counts(self.judged(plan), {CONVERT: 'start:10', '--shield-rule': 'keep_one'}, '\u8f49\u5316 10 \u00b7 shield: keep 1+', {CONVERT: 'start:10'}, 'shield: keep 1+')
        self.app.start()   # the same number with nothing but `1 turn` more is a correction: nothing comes back
        self.say({CONVERT: 'start:5'})
        self.counts(self.say({CONVERT: 'start:5,turn'}), {CONVERT: 'start:5,turn'}, TURN, ends=TURN)

    def test_each_of_the_two_has_its_own_turn(self):
        for flags, left, text in (({TWO: 'h', CONVERT: 'start:5,turn'}, {TWO: 'h'}, '2\u6d88: \u5fc3'), ({TWO: 'h,turn', CONVERT: 'start:5'}, {CONVERT: 'start:5'}, FIVE), ({TWO: 'h,turn', CONVERT: 'start:5,turn'}, {}, 'plain')):
            with self.subTest(flags):
                self.counts(self.judged(self.moved(flags=flags)), left, text, left)
        self.assertIn('| 2-match and convert for one turn is used up |', (self.session.folder / 'actions.log').read_text(encoding='utf-8'))
        self.app.start(flags={TWO: 'h,turn', CONVERT: 'start:5'})   # a wave ends with a move
        self.assertEqual(self.step('next')['flags'], {CONVERT: 'start:5'})

    def test_what_does_not_use_it_up(self):
        """A plan without Go, Re-plan, a Go that the check refuses, a Go without a touch; a dialog after the touch; a step in the place of the result."""
        self.app.start(flags={CONVERT: 'start:5,turn'})
        still = lambda answer: self.counts(answer, {CONVERT: 'start:5,turn'}, TURN, ends=TURN)   # noqa: E731
        first = self.app.plan(shot())
        still(first)
        second = self.app.plan(frame=first['frame_ids'][0], exclude=[first['plan']])
        still(second)
        still(self.app.confirm(second['plan'], lambda: shot(80, other())))   # refused: the board is another one
        plan = self.app.plan(shot())
        self.assertTrue(self.app.confirm(plan['plan'], shot)['go'])
        still(self.app.result(plan['plan'], None, touch='not_sent'))
        plan = self.moved(flags={CONVERT: 'start:5,turn'})
        type(self).screen = dict(dialog=['x'])
        still(self.judged(plan, lambda: frame(other(), bars=None)))
        type(self).screen = {}
        self.step('same')
        self.assertEqual(self.session.twos.says(self.session.flags), '+kept')
        self.moved(flags={TWO: 'h,turn', CONVERT: 'start:5,turn'})
        self.step('same')
        self.assertEqual(SAYS[self.session.twos.says(self.session.flags)], SAYS['kept'].replace('2\u6d88 (1 turn) still counts', '2\u6d88 and \u8f49\u5316 (1 turn) still count'))

    def test_a_lost_answer_of_the_result(self):
        plan = self.moved(flags={CONVERT: 'start:5,turn', **TOTAL})
        self.judged(plan)
        again = self.app.result(plan, shot(60, other(), art=46))
        self.assertEqual((again['refused']['code'], again['rules_now']['flags']), ('plan_gone', TOTAL))

    def test_auto_holds_its_turn_and_goes_on_after_it(self):
        self.app.start(mode='auto-wave', flags={CONVERT: 'start:5,turn'})
        self.step('same', mode='auto-wave', icon_read='unknown')
        held = self.app.plan(shot())
        self.assertEqual((held['auto']['may_continue'], held['auto']['code'], held['rules_now']['line']), (False, 'first_live_kind', TURN), held)
        said = 'Auto does not play with \u8f49\u5316 yet. Tap Plan, look at the path, then tap Go.'   # review 173P, L5: the rule that he set, and not `a rare kind of board`
        self.assertEqual((held['auto']['phone'], self.app.confirm(held['plan'], shot)['refused']['phone']), (said, said))
        self.judged(self.moved(flags={CONVERT: 'start:5,turn'}))
        self.step('same', mode='auto-wave', icon_read='unknown')
        plan = self.app.plan(shot(60, other()))
        self.assertEqual((plan.get('first_live_kind'), plan['auto']['may_continue'], [r for r in plan['rules'] if r['rule'] == CONVERT]), (None, True, []), plan)


class AnotherBattle(Row):
    """The coin count says that another battle has begun, and the service did not see the end of the one before."""
    def test_the_words_name_what_is_to_check(self):
        for flags, sign in (({CONVERT: 'start:5'}, '\u8f49\u5316'), ({TWO: 'h'}, '2\u6d88'), ({TWO: 'h', CONVERT: 'start:5,turn'}, '2\u6d88 and \u8f49\u5316')):
            with self.subTest(sign):
                self.app.start(mode='auto-wave', flags=flags)
                self.step('same', mode='auto-wave', icon_read='unknown')
                look(self, coins(120))
                self.step('same', mode='auto-wave', icon_read='unknown')
                answer = self.app.plan(coins(0))
                self.counts(answer, flags, line(flags), opened=True, ends=line(flags))
                self.assertEqual((answer['refused']['code'], answer['refused']['phone']), ('rules_check', f'Another battle has begun. Check {sign} (tap Strategy, then Use), then tap Auto.'), answer)
                self.assertLessEqual(len(answer['refused']['phone']), 90)
                self.assertIn(f'{sign} was set for another battle: ', answer['refused']['text'])
                self.assertEqual(self.service.bridge._rules_warning(self.session), [f'rules to check ({line(flags)}): another battle has begun: check {sign}'])   # the app shows the end of it with a path
                self.counts(self.say(flags), flags, line(flags), *((flags, None) if 'turn' not in flags.get(CONVERT, '') else ({TWO: 'h'}, TURN)))   # the same set again: it counts in this battle too
        self.app.start(flags={CONVERT: 'start:5'})
        look(self, coins(120))
        look(self, coins(0))
        self.assertEqual(self.step('next')['flags'], {})   # without a word of his the one of the battle before does not go on


class OtherApps(battle.Moves):
    """An app from before this order: its list, its version and its answers are those of before, and the row is not there for it."""
    def test_the_three_lists_and_the_words(self):
        self.assertEqual(self.app.get('health')['features'], ['options', 'board', 'twos_stay', 'turned_runes', 'nobody_looks', 'long_list', 'use_count'])
        lists = [self.app.get(name)['options'] for name in ('options', 'options?twos_stay', LIST)]
        self.assertEqual([CONVERT in {r['id'] for r in one['wave']} for one in lists], [False, False, True])
        self.assertEqual(len({one['version'] for one in lists}), 3)
        for wrong in ('options?turned_runes', 'options?turned_runes&twos_stay', 'options?twos_stay&turned_runes&board', 'options?', 'options?twos_stay=1'):
            with self.subTest(wrong), self.assertRaisesRegex(ValueError, '^404'):
                self.app.get(wrong)

    def test_a_session_of_such_an_app(self):
        for says in ({}, dict(twos_stay=True)):
            with self.subTest(says):
                self.app.start(**says)
                name = 'options?twos_stay' if says else 'options'
                version = self.app.get(name)['options']['version']
                refused = self.app.post('session/rules', dict(options=version, flags={CONVERT: 'start:5'}))
                self.assertEqual((refused['refused']['code'], refused['refused']['option'], refused['rules_now']['line']), ('rules_refused', CONVERT, 'plain'), refused)
                self.assertIn('this app does not have its row', refused['refused']['text'])
                gone = self.app.post('session/rules', dict(options=self.app.get(LIST)['options']['version'], flags={}))
                self.assertEqual(gone['refused']['code'], 'options_changed')   # the list of a newer app is not its list
                for call, body in (('session/wave', dict(step='same', flags={CONVERT: 'start:5,turn'})), ('session/start', dict(mode='preview', flags={CONVERT: 'start:5,turn'}, **says))):
                    with self.assertRaisesRegex(ValueError, '^400.*--convert for one `turn` is only for a session that began with turned_runes'):
                        self.app.post(call, body)
                self.app.start(flags={CONVERT: 'start:5'}, **says)   # a call of a tool: a rule of ONE wave, as each other one
                self.assertEqual(self.app.post('session/wave', dict(step='next'))['flags'], {})

    def test_what_the_word_needs(self):
        for bad in (dict(turned_runes=True), dict(turned_runes=1, twos_stay=True), dict(turned_runes='yes', twos_stay=True)):
            with self.subTest(bad), self.assertRaisesRegex(ValueError, '^400.*turned_runes'):
                self.app.start(**bad)
        self.app.start(twos_stay=True, turned_runes=False)
        self.assertEqual(self.session.twos.asks, dict(twos_stay=True, turned_runes=False, long_list=False))
        self.assertNotIn('turned_runes', (self.session.folder / 'actions.log').read_text(encoding='utf-8'))


class Lists(unittest.TestCase):
    def test_the_lists_of_before_are_the_new_one_without_the_rows(self):
        news = {CONVERT, '--first-wave-no'}   # (the second one is of work order 177: test_not_first.py. Its list does not have the key `1st only` of `Never clear`)
        for stay in (False, True):
            old, new = (options.listing('full', ['1-28'], twos_stay=stay, turned_runes=turned) for turned in (False, True))
            less = {**new, 'wave': [r for r in new['wave'] if r['id'] not in news], 'not_together': [p for p in new['not_together'] if not news & set(p['ids'])]}
            keep = next(r for r in less['wave'] if r['id'] == '--keep')
            keep['choices'] = [*keep['choices'], dict(value='first', label='1st only')]
            self.assertEqual({**less, 'version': None}, {**old, 'version': None})
            self.assertNotEqual(old['version'], new['version'])
            self.assertEqual([p for p in new['not_together'] if CONVERT in p['ids']], [dict(ids=['--l-groups', CONVERT], rule='both', phone='L shapes go alone: clear the other rules first.')])   # (with `long_list` the row of the three shapes has this pair)
            self.assertEqual({r['kind'] for r in old['wave']}, {'one', 'set'})   # an app of before knows no other kind
            self.assertEqual([sum(len(options.keys(r)) for r in options.wave_rows(stay, turned)) for turned in (False, True)], [12, 14])

    def test_the_row(self):
        wave = options.listing('full', [], **KNOWS)['wave']
        at = [r['id'] for r in wave].index(CONVERT)
        self.assertEqual(wave[at - 1]['id'], TWO)   # beside the other rule about the team
        self.assertEqual(json.loads(json.dumps(wave[at])), dict(id=CONVERT, title='First runes turn (\u8f49\u5316)', group='team', kind='number', before='start:', least=1, most=30, begin=5, join=',', short='\u8f49\u5316',
                                                               choices=[dict(value='turn', label='1 turn')]))
        self.assertEqual(options.keys(ROW), [(None, ['\u2212', '5', '+', '1 turn'])])
        self.assertTrue(ROW['least'] <= ROW['begin'] <= ROW['most'])
        shields = {'--first-runes', '--first-wave-have-enhanced', '--type-runes', '--equal-groups', '--most-combos'}   # work order 179
        self.assertEqual({r['id'] for r in options.TABLE if 'room' in r}, {CONVERT, '--first-wave-no', '--shape-groups', *shields})   # (the row of the shapes and these five: for `long_list`)
        self.assertEqual({r['room'] for r in options.TABLE if 'room' in r}, set(server.FEATURES) & {r['id'] for r in options.TABLE if r['where'] == 'session'} - {'twos_stay'})   # the word of `health`, of the query and of the session start


class Sets(unittest.TestCase):
    def test_each_number_with_and_without_the_key(self):
        for number, turn in itertools.product(range(1, 31), ('', ',turn')):
            flags = {CONVERT: f'start:{number}{turn}'}
            self.assertEqual(options.check(flags, **KNOWS), flags)
            self.assertEqual(rules.typed(flags), {CONVERT: f'start:{number}'})   # nothing of `turn` goes to spin.sh
            self.assertEqual(line(flags), f'\u8f49\u5316 {number}' + ' (1 turn)' * bool(turn))
            self.assertFalse(options.enemy(flags))   # another enemy does not make it wrong
        self.assertEqual(options.row(CONVERT)['most'], 30)

    def test_what_is_no_number(self):
        for value in ('start:0', 'start:31', 'start:99', 'start:05', 'start:5,', 'start:5,turn,turn', 'start:5,later', 'turn', 'turn,start:5', '5', 'start:', 'wood:5', 'start:+5', 'start: 5', 'start:\u0665', 'start:start:5', ''):
            with self.subTest(value), self.assertRaises(options.NotTaken) as refused:
                options.check({CONVERT: value, '--overlay': 'grid'}, **KNOWS)
            self.assertEqual(refused.exception.option, CONVERT)
        words = f'The PC does not take this rule: {options.title(CONVERT)}. The rules did not change.'
        self.assertLessEqual(len(words), 90)

    def test_it_goes_with_each_other_row_but_the_l_shapes(self):
        mine = {r['id']: r for r in options.wave_rows(**KNOWS)}
        for name, r in mine.items():
            value = r['choices'][0]['value']
            if name in (CONVERT, '--l-groups'):
                continue
            flags = {name: value, CONVERT: 'start:5,turn'}
            self.assertEqual(options.check(flags, **KNOWS), flags)
        with self.assertRaises(options.NotTaken) as refused:
            options.check({'--l-groups': '2', CONVERT: 'start:5'}, **KNOWS)
        self.assertEqual((refused.exception.option, phone_texts.own('rules_refused', f'{refused.exception.text}. Nothing changed')), ('--l-groups', 'L shapes go alone: clear the other rules first.'))

    def test_the_line_always_names_it(self):
        """What the bar shows is what counts: never behind `+N`, with each set of the two other rules that are always named and with rules that give way."""
        longest = 0
        many = {'--first-combos': '8+', '--total-combos': '10+', '--keep': 'w,f', '--clear-all': 'l,d,h', '--move-time-ms': '1500', '--overlay': 'grid'}
        colours = [','.join(some) for n in range(1, 7) for some in itertools.combinations('wfgldh', n)]
        for two, number, shield, more in itertools.product([None, *(c + when + turn for c in colours for when in ('', ',first', ',later') for turn in ('', ',turn'))], ('start:5', 'start:30,turn'), (None, 'clear_all', 'keep_one'), ({}, TOTAL, many)):
            flags = {**more, **({TWO: two} if two else {}), CONVERT: number, **({'--shield-rule': shield} if shield else {})}
            text = line(flags)
            rest = re.search(r'(?: \u00b7)? \+(\d+)$', text)
            shown = (text[:rest.start()] if rest else text).split(options.JOIN)
            for name in options.ALWAYS:
                if name in flags:
                    self.assertIn(options.parts({name: flags[name]})[0], shown, text)
            self.assertEqual(len(shown) + int(rest[1] if rest else 0), len(options.parts(flags)), text)
            if options._room(text) > options.LINE:   # only these, and the count of the rest
                self.assertEqual(shown, [options.parts({name: flags[name]})[0] for name in options.ALWAYS if name in flags])
            longest = max(longest, options._room(text))
        self.assertEqual(longest, 73)   # (71 without a call with `not 1st`, which the panel does not have beside `1 turn`)
        self.assertEqual(line({TWO: 'w,f,turn', CONVERT: 'start:5', **TOTAL}), 'total 5+ \u00b7 2\u6d88: \u6c34\u706b (1 turn) \u00b7 \u8f49\u5316 5')
        self.assertEqual(line({CONVERT: 'start:40'}), '\u8f49\u5316 40')   # a number of another call, which the row does not have
        self.assertEqual(options.line({CONVERT: 'start:5', **many}), 'first 8+ \u00b7 total 10+ \u00b7 keep: \u6c34\u706b \u00b7 +4')   # an app of before cuts a line at 40, so nothing pushes its own words out


class Memory(unittest.TestCase):
    def test_the_two_do_not_know_each_other(self):
        """1,000 random orders of what happens in a session: what the pair says about one rule is what a memory for this rule alone says, and the other rules of a wave are never touched."""
        dice = random.Random(173)
        values = {TWO: ['w', 'h', 'w,h', 'w,turn', 'h,first,turn', 'w,h,turn'], CONVERT: ['start:5', 'start:10', 'start:5,turn', 'start:10,turn']}
        both = 0
        for _ in range(1000):
            team, alone = twos.Team(True, True), {TWO: twos.Twos(True), CONVERT: twos.Turned(True)}
            flags, mine = {}, {TWO: {}, CONVERT: {}}
            for _ in range(12):
                act = dice.choice(('said', 'played', 'next', 'look'))
                if act == 'said':
                    new = {name: dice.choice(some) for name, some in values.items() if dice.random() < 0.7}
                    team.said(flags, {**TOTAL, **new})
                    for name, one in alone.items():
                        one.said(mine[name], {k: v for k, v in new.items() if k == name})
                        mine[name] = {k: v for k, v in new.items() if k == name}
                    flags = {**TOTAL, **new}
                elif act == 'played':
                    changed = dice.choice((True, False, None))
                    flags = team.played(flags, changed)
                    mine = {name: one.played(mine[name], changed) for name, one in alone.items()}
                elif act == 'next':
                    over = dice.random() < 0.3
                    stays = team.stays(flags, over)
                    flags = team.next(flags, over)
                    self.assertEqual(flags, stays)
                    mine = {name: one.next(mine[name], over) for name, one in alone.items()}
                else:
                    many = dice.random() < 0.5
                    with patch.object(twos.counter, 'collected', lambda _: many), patch.object(twos.counter, 'begins', lambda _: not many):
                        why = team.look(None, flags)
                        self.assertEqual(bool(why), any([one.look(None, mine[name]) for name, one in alone.items()]))
                said = {k: v for k, v in flags.items() if k in values}
                self.assertEqual(said, {**mine[TWO], **mine[CONVERT]})
                self.assertEqual(flags.get('--total-combos'), '5+' if '--total-combos' in flags else None)
                self.assertEqual(team.stays(flags, False), {k: v for name, one in alone.items() for k, v in one.stays(mine[name], False).items()})
                words = [one.says(mine[name]) for name, one in alone.items()]
                self.assertEqual(team.says(flags), f'{words[0]}+{words[1]}' if words[1] else words[0])
                self.assertTrue(team.says(flags) == '' or SAYS[team.says(flags)])
                self.assertEqual(bool(team.check), any(one.check for one in alone.values()))
                self.assertFalse('kept' in words and {'over', 'back'} & set(words), words)   # one move judges both
                both += all(words)
        self.assertGreater(both, 50)

    def test_the_words(self):
        self.assertEqual(set(SAYS), {'kept', 'over', 'back', *(f'{two}+{turned}' for two in ('', 'kept', 'over', 'back') for turned in ('kept', 'over', 'back'))})
        for key, text in SAYS.items():
            self.assertLessEqual(len(text), 90, key)
            self.assertNotIn('--', text)
            two, _, turned = key.partition('+')
            if 'kept' not in key or two in ('', turned):
                self.assertEqual(('2\u6d88' in text, '\u8f49\u5316' in text), (bool(two), bool(turned)), key)
            self.assertEqual(text.startswith('Was the last move played? '), 'kept' in key)
        self.assertEqual(SAYS['over+back'], '2\u6d88 and \u8f49\u5316 (1 turn) are over: the \u8f49\u5316 of the battle counts again.')


if __name__ == '__main__':
    unittest.main()
