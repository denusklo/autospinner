"""Work order 177, part 1 (issue #181): the row `Not in 1st batch` (`--first-wave-no`) below `Never clear` (`--keep`): one type that never clears in the whole move, and at the same time another one that only does not
clear in the first batch. The two lists of before, byte for byte; what a set can be; the FORM of a rule for each app (options.shown, rules.offer); and over HTTP, with the frames of test_bridge.py (made up: no
recording, no device): the plans, the green grid, Auto, `no Go`, Next wave, and what is no path. The 60 recorded boards and the classes of the installed app are in REPORT.md, work order 177."""
from hashlib import sha256
import itertools
import json
from pathlib import Path
import re
import sys
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_bridge as base  # noqa: E402
import test_grid as grid  # noqa: E402
import core  # noqa: E402
import defender  # noqa: E402
import drag  # noqa: E402
import options  # noqa: E402
import phone_texts  # noqa: E402
import plan_replay  # noqa: E402
import rules  # noqa: E402
import seam  # noqa: E402
import server  # noqa: E402

KEEP, NO, HAVE, CLEAR = '--keep', '--first-wave-no', '--first-wave-have', '--clear-all'
KNOWS, STAYS, OLD = dict(twos_stay=True, turned_runes=True), dict(twos_stay=True), {}   # the installed app of 2026-12-27, the app of order 171, and each one before
LIST = 'options?twos_stay&turned_runes'
SETS = [''.join(some) for n in range(1, 7) for some in itertools.combinations('wfgldh', n)]
said = ','.join
ALL_MARKED = 'No path: all six types are marked, so no rune can clear. Tap Rules.'
TOO_FEW = 'No path: the runes that can clear in the 1st batch are too few for a combo. Tap Rules.'


def refusal(flags, **knows):
    """(the option, the words for the phone) with which `session/rules` refuses FLAGS."""
    try:
        options.check(flags, **knows)
    except options.NotTaken as error:
        return error.option, phone_texts.own('rules_refused', f'{error.text}. Nothing changed')
    return None


class Lists(unittest.TestCase):
    BEFORE = {   # the hash of the whole text of each list at 05d340b3, for a team list of one: a change of one letter of them is a change for an app that is out there
        'options': ('cd7a8ba91921', 'b2ed2dfa16ffb999'), 'options?twos_stay': ('1f1e61b5e774', '557fdbe70485ac60'), LIST: ('a937a6edc29e', '88b01f640143e885')}

    def test_the_lists_of_before_stay_byte_for_byte(self):
        for name, knows in (('options', OLD), ('options?twos_stay', STAYS)):
            found = options.listing('full', ['1-28'], **knows)
            self.assertEqual((found['version'], sha256(json.dumps(found, ensure_ascii=False).encode()).hexdigest()[:16]), self.BEFORE[name], name)

    def test_the_new_list_is_the_one_of_before_with_the_row_and_without_the_key(self):
        found = json.loads(json.dumps(options.listing('full', ['1-28'], **KNOWS)))
        ids = [r['id'] for r in found['wave']]
        self.assertEqual(ids[ids.index(KEEP) + 1], NO)   # directly below `Never clear`
        row = found['wave'].pop(ids.index(NO))
        self.assertEqual(row, dict(id=NO, title='Not in 1st batch', group='enemy', kind='set', join=',', short='never 1st', choices=[dict(value=v, label=sign) for v, sign in options.COLOURS]))
        keep = found['wave'][ids.index(KEEP)]
        self.assertEqual([c['value'] for c in keep['choices']], list('wfgldh'))   # the key `1st only` is gone: the new row says it
        keep['choices'].append(dict(value='first', label='1st only'))
        new, found['not_together'] = [p for p in found['not_together'] if NO in p['ids']], [p for p in found['not_together'] if NO not in p['ids']]
        self.assertEqual([(p['ids'], p['rule']) for p in new], [([HAVE, NO], 'same_value'), ([CLEAR, NO], 'same_value'), ([KEEP, NO], 'same_value'), (['--l-groups', NO], 'both')])
        found.pop('version')
        version = sha256(json.dumps(found, sort_keys=True).encode()).hexdigest()[:12]
        whole = dict(version=version, **found)
        self.assertEqual((version, sha256(json.dumps(whole, ensure_ascii=False).encode()).hexdigest()[:16]), self.BEFORE[LIST])   # so nothing else is another one

    def test_who_has_the_row(self):
        self.assertEqual([options.own_rows(**knows) for knows in (OLD, STAYS, KNOWS)], [(), (), (NO,)])
        self.assertEqual({name: tuple(knows) for name, knows in server.LISTS.items() if NO in options.own_rows(**knows)}, {'/v1/' + LIST: ('twos_stay', 'turned_runes'), '/v1/' + LIST + '&long_list': ('twos_stay', 'turned_runes', 'long_list')})
        self.assertEqual(sum(len(options.keys(r)) for r in options.wave_rows(**KNOWS)), 14)   # the room of the installed app (Options.MOST_LINES)
        for knows in (OLD, STAYS):
            option, _ = refusal({NO: 'w'}, **knows)
            self.assertEqual(option, NO)   # the old panel has no such row


class Sets(unittest.TestCase):
    def test_each_two_sets_of_types(self):
        """63 x 63 pairs of marks: two sets without a common type are taken as they are, and the solver gets each demand; a type in both rows is refused, with the words of the pair."""
        words = "One colour cannot be in 'Never clear' and in 'Not in 1st batch': the first is enough."
        for never, first in itertools.product(SETS, SETS):
            flags = {KEEP: said(never), NO: said(first)}
            if set(never) & set(first):
                self.assertEqual(refusal(flags, **KNOWS), (KEEP, words))
                continue
            self.assertEqual(options.check(flags, **KNOWS), flags)
            got = rules.typed(flags)
            if len(never + first) == 6:   # no rune can clear in the first batch, so none can clear at all: the solver says it at once
                self.assertEqual(set(got), {KEEP})
                self.assertEqual(sorted(got[KEEP].split(',')), sorted('wfgldh'))
            else:
                self.assertEqual(got, flags)
            self.assertEqual(options.shown(flags, **KNOWS), flags)
            self.assertTrue(options.enemy(flags))

    def test_the_pairs_with_the_other_rows(self):
        for other, words in ((HAVE, "One colour cannot be in 'Must clear, 1st batch' and in 'Not in 1st batch'."), (CLEAR, "One colour cannot be in 'Clear a colour' and in 'Not in 1st batch'.")):
            for one, two in itertools.product(('w', 'w,f', 'd,h', 'w,f,g,l,d,h'), ('w', 'f,g', 'l', 'd,h')):
                broken = bool(set(one.split(',')) & set(two.split(',')))
                self.assertEqual(refusal({other: one, NO: two}, **KNOWS), (other, words) if broken else None, (other, one, two))
            self.assertLessEqual(len(words), 90)
        self.assertEqual(refusal({CLEAR: 'w,most', NO: 'w'}, **KNOWS)[0], CLEAR)   # also the wish: the list of the app knows the types of a row, not its key
        self.assertIsNone(refusal({CLEAR: 'w,most', NO: 'f', KEEP: 'd', HAVE: 'l'}, **KNOWS))
        self.assertEqual(refusal({'--l-groups': '2', NO: 'w'}, **KNOWS), ('--l-groups', 'L shapes go alone: clear the other rules first.'))
        for name, r in {r['id']: r for r in options.wave_rows(**KNOWS)}.items():   # and each other row goes with the two
            if name not in (KEEP, NO, '--l-groups'):
                value = 'start:5' if r['kind'] == 'number' else r['choices'][-1 if r['kind'] == 'one' else 0]['value']
                flags = {KEEP: 'd', NO: 'h', name: value}
                self.assertEqual(options.check(flags, **KNOWS), flags)

    def test_a_set_that_is_none(self):
        for value in ('', 'x', 'f,w', 'w,w', 'w,first', 'first', 'fire', 'w,', 'W', 'w,most'):
            self.assertEqual(refusal({NO: value, '--overlay': 'grid'}, **KNOWS)[0], NO, value)

    def test_a_call_of_before_is_taken(self):
        """`--keep=w,first` is no key of the new list, and `--first-wave-no=w` none of the old one. Each call that took them before takes them now."""
        for flags in ({KEEP: 'w,first'}, {KEEP: 'w,first', NO: 'f'}, {KEEP: 'f,g,first', '--total-combos': '5+'}):
            self.assertEqual(options.check(flags, **KNOWS), flags)
            self.assertEqual(rules.check_flags(flags), flags)
        for flags, option, words in (({KEEP: 'w,first', HAVE: 'w'}, HAVE, "One colour cannot be in 'Must clear, 1st batch' and in 'Not in 1st batch'."),   # the words name the row that this app has
                                     ({KEEP: 'w,first', CLEAR: 'w'}, CLEAR, "One colour cannot be in 'Clear a colour' and in 'Not in 1st batch'."),
                                     ({KEEP: 'first'}, KEEP, "Mark the colours too: '1st only' says only in which batch."), ({KEEP: 'f,w,first'}, KEEP, None)):
            self.assertEqual(refusal(flags, **KNOWS), (option, words))
        self.assertEqual(refusal({KEEP: 'w,first', HAVE: 'w'}), (HAVE, "One colour cannot be 'must clear' and 'never' in the first batch."))   # and an app of before reads its own

    def test_a_wave_step_that_says_one_type_two_times(self):
        """The two demands hold together for one type, so a call of before that says both is taken (a wave step, `Use rule`). Only the panel has one place for a type."""
        for flags in ({KEEP: 'w', NO: 'w,f'}, {KEEP: 'w,f', NO: 'w'}):
            self.assertIsNone(options.apart(flags, **KNOWS))
            self.assertEqual(options.apart(flags, panel=True, **KNOWS).option, KEEP)
            self.assertIsNone(options.apart(flags))
            self.assertEqual(rules.typed(flags), flags)
        self.assertEqual([options.apart({one: 'w', NO: 'w'}, **KNOWS).option for one in (HAVE, CLEAR)], [HAVE, CLEAR])
        self.assertEqual(options.apart({'--l-groups': '1', NO: 'w'}, **KNOWS).option, '--l-groups')

    def test_no_first_batch_is_no_batch(self):
        for flags in ({NO: said('wfgldh')}, {KEEP: said('wfgldh') + ',first'}, {KEEP: 'w,f', NO: 'g,l,d,h'}, {KEEP: 'w,f', NO: 'wood,light,dark,heart'}, {KEEP: 'w,f,g,l,d', NO: 'w,h'}, {NO: 'g,l,d', KEEP: 'w,f,h,first'}):
            got = rules.typed({**flags, '--total-combos': '5+'})
            self.assertEqual((set(got), set(got[KEEP].split(','))), ({KEEP, '--total-combos'}, set('wfgldh')), flags)
        for flags in ({KEEP: 'w,f', NO: 'g,l,d'}, {NO: 'w,f,g,l,d'}, {KEEP: 'w,f,g,l,d'}):
            self.assertEqual(rules.typed(flags), flags)


class Form(unittest.TestCase):
    """What the service offers has the form of the list that THIS app has, so its panel can mark it and Use sends it back."""
    def test_the_rules_that_count(self):
        """Each form of the two rules, for the three kinds of app: the panel can mark all of it, the demands are the same ones, and the service takes the set back."""
        cases = {   # as they were said -> as the installed app marks them, as an app without the row marks them
            (('--keep', 'w,first'),): ({NO: 'w'}, {KEEP: 'w,first'}), ((NO, 'dark,water'),): ({NO: 'dark,water'}, {KEEP: 'w,d,first'}), ((KEEP, 'w'), (NO, 'f')): ({KEEP: 'w', NO: 'f'},) * 2,
            ((KEEP, 'f,first'), (NO, 'd')): ({NO: 'f,d'}, {KEEP: 'f,first', NO: 'd'}), ((KEEP, 'd,first'), (NO, 'f,d')): ({NO: 'f,d'}, {KEEP: 'd,first', NO: 'f,d'}),
            ((KEEP, 'w'), (NO, 'w,f')): ({KEEP: 'w', NO: 'f'}, {KEEP: 'w', NO: 'w,f'}), ((KEEP, 'w,f'), (NO, 'w')): ({KEEP: 'w,f'}, {KEEP: 'w,f', NO: 'w'}),
            (('--prefer', 'f,w'),): ({CLEAR: 'w,f,most'},) * 2, ((CLEAR, 'w,most'), (KEEP, 'f')): ({CLEAR: 'w,most', KEEP: 'f'},) * 2, (): ({}, {}),
        }
        for flags, (new, old) in cases.items():
            flags = {**dict(flags), '--total-combos': '5+'}
            with self.subTest(flags):
                for knows, want in ((KNOWS, new), (STAYS, old), (OLD, old)):
                    found = options.shown(flags, **knows)
                    self.assertEqual(found, {**want, '--total-combos': '5+'})
                    self.assertEqual({k: set(rules.members(v)) for k, v in rules.demands(found).items()}, {k: set(rules.members(v)) for k, v in rules.demands(flags).items()})   # not one demand more or less
                    self.assertEqual(options.line(found, **knows).replace('\u706b\u6697', '\u6697\u706b'), options.line(found, **knows).replace('\u706b\u6697', '\u6697\u706b'))
        for never, first in itertools.product(['', *SETS], ['', *SETS]):   # what the panel itself sends stays as it is
            flags = {**({KEEP: said(never)} if never else {}), **({NO: said(first)} if first else {})}
            if not set(never) & set(first):
                self.assertEqual(options.shown(flags, **KNOWS), flags)
                self.assertEqual(options.check(options.shown(flags, **KNOWS), **KNOWS), flags)

    def test_the_rule_of_a_crest(self):
        """A round crest: no rune of its type in the first batch. The app adds the rule to its set while the wave has no other value for the name of the option (Turns.kt, `reading`)."""
        crest = defender.Reading('first_no', 'd', ('--first-wave-no=d',), marks=[])
        cases = (   # the rules of the wave as this app has them, what it is offered, and what its panel marks after it
            (KNOWS, {}, {NO: 'd'}, {NO: 'd'}), (KNOWS, {KEEP: 'f'}, {NO: 'd'}, {KEEP: 'f', NO: 'd'}), (KNOWS, {NO: 'd'}, {NO: 'd'}, {NO: 'd'}),
            (KNOWS, {NO: 'f'}, {KEEP: 'd,first'}, {NO: 'f,d'}),   # the row has another value: under the other name the app can add it, and its panel then marks both in the one row
            (KNOWS, {KEEP: 'w', NO: 'f'}, {NO: 'd'}, None),   # both names are taken: no key in the app, and he marks it in the panel
            (STAYS, {}, {KEEP: 'd,first'}, {KEEP: 'd,first'}), (STAYS, {KEEP: 'f'}, {NO: 'd'}, {KEEP: 'f', NO: 'd'}), (STAYS, {KEEP: 'f,first'}, {NO: 'd'}, {KEEP: 'f,first', NO: 'd'}))
        for knows, wave, offered, after in cases:
            with self.subTest(wave, knows=knows):
                rule = rules.icon_flags(crest, wave, options.own_rows(**knows))
                self.assertEqual(rule, offered)
                self.assertEqual(any(name in wave and wave[name] != value for name, value in rule.items()), after is None)
                if after is None:
                    continue
                both = {**wave, **rule}
                self.assertEqual(rules.check_flags(both), both)
                self.assertIsNone(options.apart(both, **knows))
                self.assertEqual(options.shown(both, **knows), after)
                self.assertTrue(rules.covers(both, crest.flags))
        self.assertTrue(rules.icon_question(crest, {}, None, None, {NO: 'd'})[1].startswith('the enemy icon reads `first_no:d` (its rule: --first-wave-no=d) and the flags of this wave do not cover it'))
        self.assertEqual([(c['defender'], c['flags']) for c in rules.defender_choices(crest, (NO,))], [('first-no-colour', {NO: 'd'}), ('tsukuyomi', {NO: 'd'})])
        self.assertEqual(rules.defender_choices(defender.Reading('first_no_colour', '', (), marks=[]), (NO,))[0]['needs'], [NO])

    def test_the_line_names_both(self):
        for knows in (KNOWS, STAYS, OLD):
            self.assertEqual(options.line({KEEP: 'f', NO: 'w'}, **knows), 'keep: \u706b \u00b7 never 1st: \u6c34')
            self.assertEqual(options.line({NO: 'w', KEEP: 'f', '--total-combos': '5+'}, **knows), 'total 5+ \u00b7 keep: \u706b \u00b7 never 1st: \u6c34')
            self.assertEqual(options.line({NO: 'w,f'}, **knows), options.line({KEEP: 'w,f,first'}, **knows))
        longest = max((options.line({KEEP: said(a), NO: said(b)}) for a in SETS for b in SETS if not set(a) & set(b)), key=options._room)
        self.assertLessEqual(options._room(longest), options.LINE, longest)
        many = {'--first-combos': '10+', '--total-combos': '10+', HAVE: 'w', KEEP: 'f,g', NO: 'l,d', '--2-match': 'h', '--shield-rule': 'clear_none', '--convert': 'start:5'}
        for flags in (dict(some) for n in range(1, len(many) + 1) for some in itertools.combinations(many.items(), n)):   # each rule has its words or is counted
            text = options.line(flags, **KNOWS)
            rest = re.search(r'(?: \u00b7)? \+(\d+)$', text)
            self.assertEqual(len((text[:rest.start()] if rest else text).split(options.JOIN)) + int(rest[1] if rest else 0), len(flags), text)


class Http(base.Http):
    """The installed app: it says both words, and its list has the two rows."""
    SAYS = KNOWS

    def start(self, flags=None, **more):
        self.app.start(**self.SAYS, **more)
        if flags is not None:
            answer = self.use(flags)
            self.assertEqual((answer.get('flags'), answer['rules_now']['flags']), (flags, flags), answer)

    def use(self, flags):
        """The tap on Use: the whole set, with the version of the list that this app has."""
        return self.app.post('session/rules', dict(options=self.app.get(LIST)['options']['version'], flags=flags))

    def shot(self, name=None, percent=80, board=None):
        picture = base.filled(percent)
        return base.raw(base.with_icon(picture, name) if name else picture, board)

    def holds(self, plan, never, first, two='', only_first=False):
        """The PLAN holds the two demands: its board and its route, played by code that is not the solver."""
        board = plan_replay.moved({(x, y): c for y, row in enumerate(plan['board']) for x, c in enumerate(row)}, [tuple(map(int, c.split(','))) for c in plan['path']])
        found = plan_replay.batches(board, two)
        self.assertTrue(found, plan)
        self.assertFalse(set(first) & set(found[0].colours), plan)
        self.assertFalse(set(never) & set(''.join(b.colours for b in found[:1 if only_first else None])), plan)
        self.assertEqual((found[0].combos, sum(b.combos for b in found)), (plan['first_batch']['combos'], plan['combos']), plan)


class Plans(Http):
    def test_both_rules_in_one_plan(self):
        for never, first, more in (('f', 'w', {}), ('w,l', 'f', {}), ('g', 'l,d', {}), ('d', 'l', {'--2-match': 'w,h'}), ('g', 'w', {'--total-combos': '5+'})):
            flags = {KEEP: never, NO: first, **more}
            with self.subTest(flags):
                self.start(flags)
                plan = self.app.plan(self.shot())
                self.assertIn('plan', plan, plan)
                self.assertEqual({r['rule']: r['value'] for r in plan['rules'] if r['source'] == 'the user, this wave'}, rules.typed(flags), plan)   # the solver got both
                self.holds(plan, never, first, more.get('--2-match', ''))
                self.assertEqual((plan['results']['KEEP_RESULT'], plan['results']['FIRST_WAVE_NO_RESULT'][-3:], plan['kept']['types']), (f'kept {never} ok', ' ok', never.replace(',', '')), plan)
                self.assertEqual(plan['rules_now']['line'], options.line(flags, **KNOWS))
                signs = options.signs(never)
                self.assertEqual(plan['warnings'][-1], f'{signs} stay{"s" if len(signs) == 1 else ""} {plan["kept"]["stays"]}%')
                self.assertTrue(self.app.confirm(plan['plan'], self.shot)['go'])
        self.use({KEEP: 'f', NO: 'w'})
        with patch.object(seam.spin_one.plan_replay, 'keeps', return_value='batch 2 clears runes that must stay: Light'):   # the second count, before any touch
            refused = self.app.plan(self.shot())['refused']
        self.assertEqual((refused['code'], refused['phone']), ('keep_count', phone_texts.TOOLS['keep_count']), refused)

    def test_a_second_count_of_the_first_batch(self):
        """Issue #191, L7: the rule was held by the solver alone. Now a count that is not the solver looks at the first batch of each such path too."""
        self.start({NO: 'w'})
        plan = self.app.plan(self.shot())
        self.assertIn('plan', plan, plan)
        text, check = max(self.session.folder.glob('t*.log')).read_text(encoding='utf-8-sig'), core.Bridge._not_first
        first = {letter for letter, _ in plan_replay.first_batch(text)[1]}
        self.assertTrue(first and 'w' not in first, first)
        cleared = re.search(r'^\[TOS\] FIRST_WAVE_CLEARED=(.*)$', text, re.M)[1]
        for name, log, types, says in (('the plan', text, 'w', None), *((f'{c} clears in it', text, c, f'the first batch clears {c}, ') for c in first), ('one of two', text, 'w,' + min(first), 'the first batch clears '),
                                       ('the solver says other cells', text.replace(cleared, cleared.partition(' ')[2]), 'w', 'the first batch clears other cells'),
                                       ('a rune that this count does not know', re.sub(r'(?m)^(\[TOS\] BOARD_ROW0=\w+)', r'\1*', text), min(first), None)):
            with self.subTest(name):
                if says is None:
                    self.assertIsNone(check(log, {NO: types}))
                    continue
                with self.assertRaises(core.Refusal) as refused:
                    check(log, {NO: types})
                self.assertEqual((refused.exception.code, refused.exception.answer()['phone']), ('not_first_count', phone_texts.LATER['not_first_count']))
                self.assertIn(says, refused.exception.text)
                self.assertIsNone(check(log, {}))   # a wave without the rule
        self.assertIsNone(check(text, {KEEP: min(first)}))   # (the types that never clear: spin_one.py)
        with patch.object(core.plan_replay, 'first_batch', return_value=(None, [('w', [(0, 0), (1, 0), (2, 0)])])):   # it stands before each plan
            self.assertEqual(self.app.plan(self.shot())['refused']['code'], 'not_first_count')

    def test_one_search_when_counting_proves_it(self):
        """Issue #191, L4 (b): no plan inside the short search is the reason for the long one. A count of the runes is none: the long search finds the same."""
        self.service.bridge.speeds['two'] = (base.FEW, base.FEW)
        self.addCleanup(self.service.bridge.speeds.pop, 'two')
        self.app.start(flags={NO: 'w,f,l,d,h'}, speed='two', **KNOWS)
        self.assertEqual(self.app.plan(self.shot())['refused']['phone'], TOO_FEW)
        self.assertEqual((self.session.folder / 'actions.log').read_text(encoding='utf-8').count('| guarded spin '), 1)

    def test_no_path_is_said_at_once_and_with_its_reason(self):
        for flags, phone in (({KEEP: 'w,f', NO: 'g,l,d,h'}, ALL_MARKED), ({NO: 'w,f,g,l,d,h'}, ALL_MARKED), ({KEEP: 'w,f,g,l,d,h'}, ALL_MARKED),
                             ({KEEP: 'w', NO: 'f,l,d,h'}, TOO_FEW),   # 2 Wood are left on this board
                             ({KEEP: 'w', NO: 'f,l', '--first-combos': '5+'}, 'With these rules only 2 combos in the 1st batch are possible at most. Tap Rules.')):
            with self.subTest(flags):
                self.start(flags)
                answer = self.app.plan(self.shot())
                self.assertEqual((answer['refused']['code'], answer['refused']['phone']), ('no_plan', phone), answer)
                self.assertNotIn('LADDER', ''.join(p.read_text(encoding='utf-8') for p in self.session.folder.glob('t*.log')))
                self.assertLessEqual(len(phone), 90)

    def test_a_path_that_clears_nothing_is_no_path(self):
        """The new row alone, with five types: two Wood are on this board, so nothing can clear. For the solver that holds the rule, and it gave a path of one step. Auto-wave played it: a turn for nothing."""
        for flags, says in (({NO: 'w,f,l,d,h'}, KNOWS), ({KEEP: 'w,f,l,d,h,first'}, OLD)):   # (and the key of an app of before)
            for mode in base.MODES:
                with self.subTest(flags, mode=mode):
                    self.app.start(mode=mode, flags=flags, enemy_read=False, **says)
                    answer = self.app.plan(self.shot())
                    self.assertEqual((answer['refused']['code'], answer['refused']['phone'], (answer['auto'] or {}).get('may_continue')), ('no_plan', TOO_FEW, False if mode == 'auto-wave' else None), answer)
        clears = core.Bridge._clears
        log = '\n'.join([*(f'[TOS] BOARD_ROW{y}={row}' for y, row in enumerate(['Water,Fire,Wood,Light,Dark,Heart'] * 5)), '[TOS] SOLVE ms=1 engine=X start=0,0 moves=1 first=0 firstAttr=0 firstRunes=0 combos={} chains=0'])
        for text, merged, why in ((log.format(1), {NO: 'w'}, None), (log.format(0), {KEEP: 'w'}, None), (log.format(0), {}, None), (log.format(0), {NO: 'w,f'}, ' the path clears nothing'),   # five runes of four other types: no proof
                                  (log.format(0) + '\n[TOS] CONVERT_TARGET=start:5 x', {NO: 'w,f,g,l,d', '--convert': 'start:5'}, ' the path clears nothing')):
            with self.subTest(merged):
                if why is None:
                    self.assertIsNone(clears(text, merged))
                else:
                    with self.assertRaises(core.Refusal) as refused:
                        clears(text, merged)
                    self.assertTrue(refused.exception.text.startswith('ABORT=first-wave-no' + why), refused.exception.text)
                    self.assertEqual(refused.exception.answer()['phone'], core.PHONE['no_plan'])

    def test_auto_plays_it_and_a_sign_opens_both(self):
        flags = {KEEP: 'f', NO: 'w'}
        self.start(flags, mode='auto-wave')
        step = lambda: self.app.post('session/wave', dict(step='same', mode='auto-wave', icon_read='unknown'))   # noqa: E731
        step()
        plan = self.app.plan(self.shot())
        self.assertEqual((plan.get('first_live_kind'), plan['auto']['may_continue']), (None, True), plan)   # no hold of its own
        self.assertTrue(self.app.confirm(plan['plan'], self.shot)['go'])
        self.assertEqual(self.app.result(plan['plan'], None, touch='not_sent')['rules_now']['flags'], flags)
        step()
        self.assertEqual(self.app.plan(*(base.frame(bars=None) for _ in range(3)))['refused']['code'], 'enemy_bar_unreadable')   # a sign that the enemy may be another one
        said_ = step()['rules_now']
        self.assertEqual((said_['open'], said_['line'], said_['flags'], said_['ends']), (True, 'keep: \u706b \u00b7 never 1st: \u6c34', flags, 'keep: \u706b \u00b7 never 1st: \u6c34'))
        self.assertEqual(self.app.plan(self.shot())['refused']['code'], 'rules_check')
        self.assertFalse(self.use(flags)['rules_now']['open'])   # the same set again: he looked
        answer = self.app.post('session/wave', dict(step='next', mode='preview'))
        self.assertEqual((answer['flags'], answer['rules_now']['line']), ({}, 'plain'), answer)   # Next wave: both go, as each rule about an enemy

    def test_no_go(self):
        """The switch "no Go" of the app: with the word about the icon nothing of such a plan needs his eye, so a tap on Plan plays it, as with one of the two rules."""
        for flags in ({KEEP: 'f', NO: 'w'}, {KEEP: 'f'}, {NO: 'w'}):
            with self.subTest(flags):
                self.start(flags)
                self.app.post('session/wave', dict(step='same', icon_read='unknown'))
                plan = self.app.plan(self.shot(), nobody_looks=True)
                self.assertIn('plan', plan, plan)
                self.assertEqual((plan['warnings'], 'unread' in plan, plan['rules_now']['open']), (plan['infos'], False, False), plan)
                self.assertTrue(self.app.confirm(plan['plan'], self.shot, nobody_looks=True)['go'])

    def test_the_check_of_a_rule_of_another_battle(self):
        """`check 2消` stands in front of the two: another battle has begun, and the line of the warning names them."""
        flags = {'--2-match': 'h', KEEP: 'f', NO: 'w'}
        self.start(flags)
        self.session.twos.each[0].check = 'the coin count was above 0 in this battle and is 0 now: another battle has begun'
        plan = self.app.plan(self.shot())
        self.assertEqual(plan['warnings'][0], 'rules to check (keep: \u706b \u00b7 never 1st: \u6c34 \u00b7 2\u6d88: \u5fc3): another battle has begun: check 2\u6d88', plan)
        self.assertEqual((plan['rules_now']['open'], plan['rules_now']['ends']), (True, 'keep: \u706b \u00b7 never 1st: \u6c34 \u00b7 2\u6d88: \u5fc3'))
        self.assertEqual(self.app.post('session/wave', dict(step='next'))['flags'], {})


class Grid(grid.Grid):
    def test_under_the_green_grid(self):
        """Only the first batch clears: the solver is asked to keep the types of both rows out of it."""
        for flags, both in (({KEEP: 'f', NO: 'w'}, 'fw'), ({KEEP: 'w,h', NO: 'l'}, 'whl')):
            with self.subTest(flags):
                self.app.start(flags=flags, **KNOWS)
                plan = self.app.plan(grid.picture(0.4))
                self.assertIn('plan', plan, plan)
                asked = [(r['rule'], set(r['value'].split(','))) for r in plan['rules'] if r['rule'] in (KEEP, NO)]
                self.assertEqual((asked, grid.FIRST in plan['warnings'], 'kept' in plan), ([(NO, set(both))], True, False), plan)
                Http.holds(self, plan, flags[KEEP], flags[NO], only_first=True)
        for flags, phone in (({KEEP: 'w,f', NO: 'g,l,d,h'}, ALL_MARKED), ({NO: 'w,f,g,l,d,h'}, ALL_MARKED), ({KEEP: 'w', NO: 'f,l,d,h'}, TOO_FEW), ({NO: 'w,f,l,d,h'}, TOO_FEW)):
            with self.subTest(flags):
                self.app.start(flags=flags, **KNOWS)
                answer = self.app.plan(grid.picture(0.4))
                self.assertEqual((answer['refused']['code'], answer['refused']['phone']), ('no_plan', phone), answer)


class Calls(Http):
    """The calls of before, for the three kinds of app: they are taken as they were, and `rules_now.flags` has the form of the list of each app."""
    def test_a_start_and_a_wave_step(self):
        for says, flags, marks in ((KNOWS, {KEEP: 'w,first'}, {NO: 'w'}), (KNOWS, {NO: 'w'}, {NO: 'w'}), (KNOWS, {KEEP: 'f', NO: 'w'}, {KEEP: 'f', NO: 'w'}), (KNOWS, {KEEP: 'w', NO: 'w,f'}, {KEEP: 'w', NO: 'f'}),
                                   (STAYS, {NO: 'w'}, {KEEP: 'w,first'}), (STAYS, {KEEP: 'w,first'}, {KEEP: 'w,first'}), (STAYS, {KEEP: 'f', NO: 'w'}, {KEEP: 'f', NO: 'w'})):
            with self.subTest(flags, says=says):
                self.app.start(flags=flags, **says)
                step = self.app.post('session/wave', dict(step='same', flags=flags))
                self.assertEqual((step['flags'], step['rules_now']['flags']), (flags, marks), step)   # `flags`: as it was sent, because the app compares the two
                self.assertEqual((self.session.flags, step['rules_now']['line'], step['rules_now']['ends']), (flags, *[options.line(marks, **says)] * 2))
                if says is KNOWS:
                    self.assertEqual(self.use(marks)['rules_now']['flags'], marks)   # and Use sends them back
        self.app.start(flags={NO: 'w'})   # each app from before order 171 reads the line only
        self.assertEqual(self.app.post('session/rules', {})['rules_now'], dict(line='never 1st: \u6c34', open=False))
        refused = self.app.rules({NO: 'w'})['refused']   # its panel has no such row (it had one until order 170): refused as before, and no title that it does not show
        self.assertEqual((refused['code'], refused['option'], refused['phone']), ('rules_refused', NO, phone_texts.LATER['rules_refused']), refused)
        self.start()
        refused = self.use({NO: 'w,x'})['refused']
        self.assertEqual((refused['option'], refused['phone']), (NO, 'The PC does not take this rule: Not in 1st batch. The rules did not change.'), refused)

    def test_the_rule_of_the_enemy_icon(self):
        """The crest of Dark. The app takes the rule out of the words of the question and adds it to its set (`Use rule`); then nothing is open, and its panel marks it."""
        for says, had, rule, marks in ((KNOWS, {}, {NO: 'd'}, {NO: 'd'}), (KNOWS, {KEEP: 'f'}, {NO: 'd'}, {KEEP: 'f', NO: 'd'}), (KNOWS, {NO: 'f'}, {KEEP: 'd,first'}, {NO: 'f,d'}), (STAYS, {}, {KEEP: 'd,first'}, {KEEP: 'd,first'}),
                                       (OLD, {}, {KEEP: 'd,first'}, None)):
            with self.subTest(had, says=says):
                self.app.start(mode='auto-wave', flags=had, **says)
                self.app.post('session/wave', dict(step='same', mode='auto-wave'))
                asked = self.app.plan(self.shot('crest_d'))['refused']
                self.assertEqual((asked['code'], asked['icon']['label'], asked['icon']['flags']), ('enemy_rule', 'first_no:d', rule), asked)
                words = re.match(r'the enemy icon reads `([^`]{1,80})`(?: \(its rule: ([^()]*)\))? and the flags of this wave do not cover it', asked['text'])   # Answers.kt, ICON and OPTION
                self.assertEqual(dict(re.fullmatch('(--[a-z-]+)=([^=]+)', part).groups() for part in words[2].split(' ')), rule)
                step = self.app.post('session/wave', dict(step='same', mode='auto-wave', flags={**had, **rule}))
                self.assertEqual((step['flags'], step['rules_now'].get('flags')), ({**had, **rule}, marks), step)
                plan = self.app.plan(self.shot('crest_d'))
                self.assertEqual((plan['auto']['may_continue'], plan['icon']['code']), (True, None), plan)
                Http.holds(self, plan, had.get(KEEP, ''), 'd')

    def test_a_second_crest(self):
        """Issue #191, L4 (a): the wave has the rule of a first crest under the other name. The panel marks both types in one row, so the rule of a second crest has a free name, and the app has its key."""
        self.app.start(mode='auto-wave', flags={NO: 'f', KEEP: 'd,first'}, **KNOWS)
        s, crest = self.session, defender.Reading('first_no', 'w', ('--first-wave-no=w',), marks=[])
        self.assertEqual(self.service.bridge._icon_rule(s, crest, s.flags), {KEEP: 'w,first'})
        self.assertEqual(self.service.bridge._icon_field(s, crest, s.flags)['flags'], {KEEP: 'w,first'})
        self.app.start(mode='auto-wave', flags={NO: 'f', KEEP: 'd,first'}, **STAYS)   # an app whose panel has no such row: both names are taken there
        self.assertEqual(self.service.bridge._icon_rule(self.session, crest, self.session.flags), {NO: 'w'})

    def test_the_choices_of_a_read(self):
        """Issue #191, L4 (c): the rules of the entries that fit the icon have the form of the list of this app, as each `flags`."""
        for says, rule in ((KNOWS, {NO: 'd'}), (STAYS, {KEEP: 'd,first'}), (OLD, {KEEP: 'd,first'})):
            self.app.start(mode='auto-wave', **says)
            answer = self.app.read(base.raw(base.with_icon(base.filled(80, arena=True), 'crest_d')), 'unlisted')
            self.assertEqual([c['flags'] for c in answer['choices']], [rule] * len(answer['choices']), answer)
            self.assertGreater(len(answer['choices']), 0)

    def test_a_wave_step_with_a_pair_that_cannot_be(self):
        self.app.start(**KNOWS)
        for flags, option, words in (({HAVE: 'w', NO: 'w'}, HAVE, "One colour cannot be in 'Must clear, 1st batch' and in 'Not in 1st batch'."), ({'--l-groups': '1', NO: 'w'}, '--l-groups', 'L shapes go alone: clear the other rules first.')):
            refused = self.app.post('session/wave', dict(step='same', flags=flags))['refused']
            self.assertEqual((refused['code'], refused['option'], refused['phone']), ('rules_refused', option, words), refused)
        self.assertEqual(self.session.flags, {})


if __name__ == '__main__':
    unittest.main()
