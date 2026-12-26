"""Work order 154: the one table of the options (options.py). No service, no recording, no device: the table against the lists of rules.py, the fields of server.py and the options of spin.sh;
each choice against the rules of spin.sh (rules.check_flags); what `session/rules` takes and refuses; the line for the status bar; the count of typed commands on a made-up log."""
import itertools
import json
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import seam  # noqa: E402  (the import path of the tools)
import core  # noqa: E402
import options  # noqa: E402
import phone_texts  # noqa: E402
import rules  # noqa: E402
import server  # noqa: E402

WAVE = {r['id']: r for r in options.wave_rows()}


def values(row):
    """What a test sets in one row: each choice alone, and for a set also the whole set."""
    alone = [c['value'] for c in row['choices']]
    return alone + ([row['join'].join(alone)] if row['kind'] == 'set' else [])


class Classes(unittest.TestCase):
    def test_every_option_of_spin_sh_and_every_session_field_has_a_class(self):
        """A new option of spin.sh, a new flag of the service or a new field of a session start fails here until somebody classes it in options.TABLE."""
        text = (seam.SCRIPTS / 'spin.sh').read_text(encoding='utf-8')
        typed = {key for keys in re.findall(r'^\s+(--[a-z|-]+)\)', text, re.M) for key in keys.split('|')}
        self.assertGreaterEqual(len(typed), 30)
        names = typed | set(rules.FLAGS) | set(rules.SESSION) | set(rules.ALWAYS) | set(rules.NOT_HERE) | (server.FIELDS['session/start'])
        self.assertEqual({name for name in names if options.cls(name) not in ('A', 'B', 'C')}, set())
        self.assertIsNone(options.cls('--a-new-option'))
        self.assertIsNone(options.cls(None))

    def test_the_table_has_no_other_name_and_no_name_twice(self):
        ids = [name for row in options.TABLE for name in (row['id'], row.get('flag')) if name]
        self.assertEqual(len(ids), len(set(ids)))
        known = set(rules.FLAGS) | set(rules.SESSION) | set(rules.ALWAYS) | set(rules.NOT_HERE) | server.FIELDS['session/start']
        self.assertEqual(set(ids) - known, set())
        for row in options.TABLE:
            self.assertIn(row['cls'], ('A', 'B', 'C'), row['id'])
            self.assertIn(row['where'], ('wave', 'session', 'service'), row['id'])
            self.assertTrue(row['why'], row['id'])
            self.assertEqual(row['where'] == 'wave', row['id'] in rules.FLAGS, row['id'])   # a rule of a wave is a flag that the service takes
            self.assertEqual(row['where'] == 'session', row['id'] in server.FIELDS['session/start'], row['id'])
        self.assertEqual({row['flag'] for row in options.TABLE if row.get('flag')}, set(rules.SESSION))

    def test_what_is_never_a_choice(self):
        """The design, section 6: no option that names cells, no mechanic, no search internal, nothing that the service decides or does not take, and no field that loosens a demand of the enemy."""
        never = {*rules.ONE_BOARD, *rules.MECHANIC, *rules.NOT_HERE, *rules.ALWAYS, '--beam', '--max-path', '--move-time-ms', '--shock-bases'}
        self.assertEqual({name: options.cls(name) for name in never if options.cls(name) != 'C'}, {})
        self.assertEqual({name for name in (*rules.FLAGS, *server.FIELDS['session/start']) if options.cls(name) == 'A'},
                         {'--first-combos', '--total-combos', '--first-wave-have', '--first-wave-no', '--clear-all', '--shield-rule', '--overlay', '--max-moves', 'team', 'speed', 'hp_floor'})
        self.assertEqual(options.cls('use_team_ignores'), 'B')
        self.assertEqual([r['id'] for r in options.wave_rows() if r['group'] == 'path'], ['--max-moves'])   # the ONE rule that is not about the enemy


class GreenGrid(unittest.TestCase):
    """Work order 164, point 6: the row `Green grid 結界地型`, the flag --overlay=grid."""
    def test_the_row(self):
        row = next(r for r in options.listing('full', [])['wave'] if r['id'] == '--overlay')
        self.assertEqual({k: v for k, v in row.items() if k != 'id'}, dict(title='Green grid 結界地型', group='enemy', kind='one', choices=[dict(value='grid', label='only 1st batch clears', short='grid')]))
        self.assertEqual(options.line({'--overlay': 'grid'}), 'grid')
        self.assertEqual(options.line({'--first-combos': '5+', '--overlay': 'grid'}), 'first 5+' + options.JOIN + 'grid')
        self.assertTrue(options.enemy({'--overlay': 'grid'}))   # a word about the enemy: to check after a sign that he may be another one
        for wrong in ('', 'frost', 'burn', 'grid,frost', 'Grid'):
            with self.subTest(wrong), self.assertRaises(options.NotTaken):
                options.check({'--overlay': wrong})

    def test_it_goes_with_every_other_row_and_with_a_mechanic_that_is_solved_alone(self):
        for name, row in WAVE.items():
            for value in values(row):
                flags = {name: value, '--overlay': 'grid'}
                self.assertEqual(options.check(flags), flags)
        for name, value in (('--l-groups', '3'), ('--l-groups', '2,d'), ('--squares', '3,a'), ('--colour-runes', 'f,6')):
            flags = {name: value, '--overlay': 'grid'}
            self.assertEqual(rules.check_flags(flags), flags)
            with self.assertRaisesRegex(ValueError, 'solved alone'):   # the rule of a mechanic target stays for every other option
                rules.check_flags(dict(flags, **{'--first-combos': '5+'}))

    def test_the_list_fits_the_panel_of_the_app(self):
        """The bounds are the ones of the app (android, net/Options.kt): a list above them is refused whole, and then there is no session."""
        kotlin = (HERE.parent / 'android/app/src/main/kotlin/dev/autospinner/client/net/Options.kt').read_text(encoding='utf-8')
        most = {name: int(re.search(rf'const val {name} = (\d+)', kotlin)[1]) for name in ('MOST_LINES', 'MOST_KEYS', 'MOST_TITLE', 'MOST_LABEL')}
        lines = []
        for row in options.listing('full', [])['wave']:
            self.assertTrue(0 < len(row['title']) <= most['MOST_TITLE'], row['id'])
            keys = [len(list(group)) for _, group in itertools.groupby(row['choices'], key=lambda c: c.get('part'))]   # a new line of keys where `part` changes
            self.assertLessEqual(max(keys), most['MOST_KEYS'], row['id'])
            self.assertTrue(all(0 < len(text) <= most['MOST_LABEL'] for c in row['choices'] for text in (c['label'], c.get('part') or 'x')), row['id'])
            lines += keys
        self.assertLessEqual(len(lines), most['MOST_LINES'])


class Listing(unittest.TestCase):
    def test_the_form_of_the_list(self):
        found = options.listing('full', ['1-28'])
        self.assertEqual(list(found), ['version', 'session', 'wave', 'not_together', 'presets'])
        self.assertRegex(found['version'], r'^[0-9a-f]{12}$')
        self.assertEqual(found['presets'], [])
        self.assertEqual(found['session'][0], dict(id='team', title='Team', choices=[dict(value=None, label='No profile'), dict(value='1-28', label='1-28')], default=None))
        self.assertEqual([(s['id'], s['default'], [c['value'] for c in s['choices']]) for s in found['session'][1:]], [('speed', 'full', ['fast', 'full']), ('hp_floor', 35, [35, 40, 50, 60, 70])])
        self.assertEqual(options.listing('fast', [])['session'][1]['default'], 'fast')   # the search of a session that names none is the one of the running service
        for entry in found['wave']:
            with self.subTest(entry['id']):
                self.assertEqual(set(entry) - {'join', 'short'}, {'id', 'title', 'group', 'kind', 'choices'})
                self.assertIn(entry['group'], ('enemy', 'path'))
                if entry['kind'] == 'set':
                    self.assertEqual((entry['join'], set(entry['choices'][0])), (',', {'value', 'label'}))
                    self.assertTrue(entry['short'])
                else:
                    self.assertEqual(entry['kind'], 'one')
                    self.assertNotIn('short', entry)
                    self.assertTrue(all(set(c) - {'part'} == {'value', 'label', 'short'} for c in entry['choices']), entry)
                texts = [entry['title'], entry.get('short', ''), *(t for c in entry['choices'] for t in (c['label'], c.get('short', ''), c.get('part', '')))]
                self.assertEqual([t for t in texts if '--' in t or '_' in t or len(t) > 24], [])   # words for the owner: no option name in a text
                self.assertEqual(len({c['value'] for c in entry['choices']}), len(entry['choices']))
        self.assertEqual(found['wave'][0]['choices'][1], dict(value='5+', label='5', part='at least', short='first 5+'))   # the example of the design, section 4.2
        self.assertEqual(found['wave'][0]['choices'][6], dict(value='5', label='5', part='exactly', short='first =5'))
        self.assertLess(len(json.dumps(found)), 6000)
        self.assertEqual(json.loads(json.dumps(found)), found)

    def test_the_version_changes_with_the_list(self):
        base = options.listing('full', ['1-28'])['version']
        self.assertEqual(options.listing('full', ['1-28'])['version'], base)
        self.assertNotEqual(options.listing('full', [])['version'], base)          # a team that the service does not accept any more
        self.assertNotEqual(options.listing('fast', ['1-28'])['version'], base)
        other = tuple(dict(r, title='Combos in the first batch') if r['id'] == '--first-combos' else r for r in options.TABLE)
        with patch.object(options, 'TABLE', other):
            self.assertNotEqual(options.listing('full', ['1-28'])['version'], base)   # a title
        fewer = tuple(dict(r, choices=r['choices'][:-1]) if r['id'] == '--max-moves' else r for r in options.TABLE)
        with patch.object(options, 'TABLE', fewer):
            self.assertNotEqual(options.listing('full', ['1-28'])['version'], base)   # a choice
        with patch.object(options, 'NOT_TOGETHER', options.NOT_TOGETHER[:1]):
            self.assertNotEqual(options.listing('full', ['1-28'])['version'], base)   # a rule

    def test_the_team_list_has_only_what_a_session_start_accepts(self):
        import team_profile
        accepted = options.teams()
        for name in team_profile.ids():
            try:
                team_profile.for_tools(name, False)
                self.assertIn(name, accepted)
            except ValueError:
                self.assertNotIn(name, accepted)
        self.assertEqual([c['label'] for c in options.listing()['session'][0]['choices'][1:]], accepted)   # the label is the ID: no name of a card


class Choices(unittest.TestCase):
    def test_each_choice_each_set_of_one_value_and_each_full_set_pass_the_rules_of_spin_sh(self):
        for row in WAVE.values():
            for value in values(row):
                self.assertEqual(rules.check_flags({row['id']: value}), {row['id']: value})
                self.assertEqual(options.check({row['id']: value}), {row['id']: value})
        whole = {'--first-combos': '8', '--total-combos': 'max', '--first-wave-have': 'w,f,g,l,d,h', '--clear-all': 'w,f,g,l,d,h', '--shield-rule': 'keep:3', '--max-moves': '48'}
        self.assertEqual(options.check(whole), whole)   # one value in each row (not the row `never`: it shares its colours with two rows)
        self.assertEqual(options.check({'--first-wave-have': 'w,f', '--first-wave-no': 'g,l', '--clear-all': 'd,h'}), {'--first-wave-have': 'w,f', '--first-wave-no': 'g,l', '--clear-all': 'd,h'})
        self.assertEqual(options.check({}), {})

    def test_each_pair_of_not_together_is_refused_and_no_other_pair_is(self):
        named = {frozenset(pair['ids']): pair for pair in options.NOT_TOGETHER}
        self.assertEqual(len(named), 2)
        refused = set()
        for one, two in itertools.combinations(WAVE.values(), 2):
            pair = named.get(frozenset((one['id'], two['id'])))
            for a, b in itertools.product(values(one), values(two)):
                flags = {one['id']: a, two['id']: b}
                rules.check_flags(flags)   # spin.sh takes each of them: the two rules of options.NOT_TOGETHER are new
                shared = pair is not None and bool(set(a.split(',')) & set(b.split(',')))
                try:
                    self.assertEqual(options.check(flags), flags)
                    self.assertFalse(shared, flags)
                except options.NotTaken as error:
                    self.assertTrue(shared, flags)
                    self.assertEqual(error.option, pair['ids'][0])
                    self.assertIn(pair['phone'], error.text)
                    refused.add(frozenset(flags))
        self.assertEqual(refused, set(named))
        for pair in options.NOT_TOGETHER:
            self.assertEqual(pair['rule'], 'same_value')
            self.assertTrue(all(WAVE[name]['kind'] == 'set' for name in pair['ids']))
            self.assertLessEqual(len(pair['phone']), 90)

    def test_what_session_rules_does_not_take(self):
        cases = {
            'an option that names cells': [{name: '0,0'} for name in rules.ONE_BOARD],
            'a mechanic': [{'--l-groups': '2'}, {'--squares': '3,w'}, {'--colour-runes': 'w,5'}],
            'an option that the service does not take': [{name: ''} for name in (*rules.NOT_HERE, *rules.ALWAYS)],
            'a search internal': [{'--beam': '800'}, {'--max-path': '22'}, {'--move-time-ms': '1500'}],
            'class B': [{'--first-attr-combos': '5+'}, {'--first-runes': '9+'}, {'--combo-policy': 'off'}, {'--stop-rows': '0'}, {'--first-wave-have-enhanced': 'l'}],
            'a field of a session': [{'--team': '1-28'}, {'team': '1-28'}, {'speed': 'fast'}, {'hp_floor': '50'}, {'--use-team-ignores': ''}, {'--defender': 'unlisted'}, {'--arena': ''}],
            'no option at all': [{'first-combos': '5+'}, {'--first-combos ': '5+'}, {'': '5+'}, {'--search-ms': '9'}],
            'a value outside the choices': [{'--first-combos': v} for v in ('max', '9+', '3+', '05+', '5 +', '')] + [{'--total-combos': v} for v in ('4+', '11+', '6')] + [{'--shield-rule': v} for v in ('keep:4', 'keep:1', 'keep')]
                                           + [{'--max-moves': v} for v in ('30', '129', '0')],
            'a set that is not the choices in the order of the list': [{'--clear-all': v} for v in ('f,w', 'w,w', '', 'w,', ',w', 'fire', 'w,x', 'w f', 'W')],
        }
        for name, sets in cases.items():
            for flags in sets:
                with self.subTest(name, flags=flags):
                    with self.assertRaises(options.NotTaken) as refused:
                        options.check(flags)
                    self.assertEqual(refused.exception.option, next(iter(flags)))
                    with self.assertRaises(options.NotTaken):   # and a good rule beside it does not help: all or nothing
                        options.check({'--max-moves': '32', **flags})
        for flags in (None, [], 'flags', {'--first-combos': 5}, {'--first-combos': None}, {'--first-combos': ['5+']}, {'-' * 41: '5'}, {'--first-combos': '5' * 81}):   # no object of texts: status 400, not a refusal
            with self.assertRaises(ValueError):
                options.check(flags)

    def test_a_set_that_the_rules_of_spin_sh_refuse_is_not_taken(self):
        with patch.object(rules, 'check_flags', side_effect=ValueError('flags: --max-moves cannot go with the weather')):
            with self.assertRaises(options.NotTaken) as refused:
                options.check({'--max-moves': '32'})
        self.assertEqual(refused.exception.option, '--max-moves')


class Line(unittest.TestCase):
    def test_the_words_of_the_design(self):
        self.assertEqual(options.line({}), 'plain')
        self.assertEqual(options.line({'--shield-rule': 'keep_one', '--first-wave-no': 'f'}), 'never: Fire \u00b7 shield: keep 1')   # the order of the list, not of the request
        self.assertEqual(options.line({'--first-combos': '5+', '--first-wave-have': 'w,f,g,l,d'}), 'first 5+ \u00b7 must: 5 colours')
        self.assertEqual(options.line({'--first-combos': '6', '--total-combos': 'max', '--max-moves': '32'}), 'first =6 \u00b7 total most \u00b7 path 32')
        self.assertEqual(options.line({'--clear-all': 'g,d'}), 'every: Wood, Dark')
        self.assertEqual(options.line({'--first-wave-have': 'w,f,g,l,d,h'}), 'must: all 6')
        self.assertEqual(options.line({'--first-wave-no': 'w,f,g,d'}), 'never: all but Light, Heart')

    def test_more_rules_than_fit(self):
        flags = {'--first-combos': '5+', '--total-combos': '8+', '--first-wave-have': 'w,f', '--first-wave-no': 'g', '--clear-all': 'd', '--shield-rule': 'clear_none', '--max-moves': '16'}
        self.assertEqual(options.line(flags), 'first 5+ \u00b7 shield: clear none \u00b7 +5')
        self.assertEqual(options.line({k: v for k, v in flags.items() if k != '--shield-rule'}), 'first 5+ \u00b7 total 8+ \u00b7 +4')
        self.assertEqual(options.line({'--first-wave-have': 'w,l,h', '--first-wave-no': 'f,g,d'}), 'must: Water, Light, Heart \u00b7 +1')

    def test_the_shield_rule_is_always_named(self):
        """Review 153, point 11: `first 8+ . never: 5 colours . +2` hid the shield rule. A wrong shield rule hurts the most (the design, section 5.2): the line names it at each plan."""
        self.assertEqual(options.line({'--first-combos': '8+', '--first-wave-no': 'w,f,g,l,d', '--shield-rule': 'keep_one', '--max-moves': '32'}), 'first 8+ \u00b7 shield: keep 1 \u00b7 +2')
        self.assertEqual(options.line({'--first-wave-have': 'w,f,g,d', '--first-wave-no': 'l,h', '--clear-all': 'w,f,g,d', '--shield-rule': 'clear_none'}), 'shield: clear none \u00b7 +3')
        shields, rest = [c['value'] for c in WAVE['--shield-rule']['choices']], [r for r in WAVE.values() if r['id'] != '--shield-rule']
        for shield in shields:   # each shield rule, with the longest text of each other row
            flags = {'--shield-rule': shield}
            for row in rest:
                flags[row['id']] = max(values(row), key=lambda value: len(options.line({row['id']: value})))   # noqa: B023
                text = options.line(flags)
                self.assertIn(options.line({'--shield-rule': shield}), text.split(' \u00b7 '), text)
                self.assertLessEqual(len(text), options.LINE, text)
        self.assertEqual(options.line({'--shield-rule': 'keep:5', '--first-wave-have': 'w,f,g,d', '--first-wave-no': 'l,h'}), 'shield: keep:5 \u00b7 +2')   # also a value of another call

    def test_at_most_40_characters(self):
        """The longest text of each row alone, of each two rows, and of all rows."""
        longest = {}
        for row in WAVE.values():
            sets = [row['join'].join(c) for n in range(1, 7) for c in itertools.combinations([c['value'] for c in row['choices']], n)] if row['kind'] == 'set' else values(row)
            longest[row['id']] = max(sets, key=lambda value: len(options.line({row['id']: value})))
            self.assertLessEqual(len(options.line({row['id']: longest[row['id']]})), 27, row['id'])
        for n in (2, 3, len(longest)):
            for names in itertools.combinations(longest, n):
                text = options.line({name: longest[name] for name in names})
                self.assertLessEqual(len(text), options.LINE, text)
                self.assertRegex(text, r'^[a-z]')
        self.assertLessEqual(len(options.line({name: 'x' * 80 for name in rules.FLAGS})), options.LINE)

    def test_a_rule_that_the_list_does_not_offer_is_never_left_out(self):
        """Another client can set a flag with the calls of before. The line counts it, and such a wave is never `plain`."""
        self.assertEqual(options.line({'--first-attr-combos': '5+'}), 'other: 1')
        self.assertEqual(options.line({'--first-wave-no': 'fire', '--beam': '800', '--start': '0,0'}), 'never: Fire \u00b7 other: 2')
        self.assertEqual(options.line({'--first-combos': '9+', '--shield-rule': 'keep:5'}), 'first 9+ \u00b7 shield: keep:5')   # a value of another call that is no choice
        self.assertEqual(options.line({'--first-combos': 'max'}), 'first max')
        self.assertEqual((options.line({'--combo-policy': 'auto'}), options.line({'--combo-policy': 'off'})), ('plain', 'other: 1'))   # the default that the service adds by itself is no rule

    def test_which_rules_are_about_the_enemy(self):
        self.assertFalse(options.enemy({}))
        self.assertFalse(options.enemy({'--max-moves': '32'}))
        for name in rules.FLAGS:
            if name != '--max-moves':
                self.assertTrue(options.enemy({name: 'x', '--max-moves': '32'}), name)   # every flag that the list does not offer counts as a rule about the enemy
        self.assertFalse(options.enemy({'--combo-policy': 'auto', '--max-moves': '32'}))   # but not the default of spin.sh


class Texts(unittest.TestCase):
    def test_the_refusals_have_their_texts(self):
        self.assertEqual({code: phone_texts.LATER[code] for code in ('rules_refused', 'options_changed', 'rules_check')},
                         dict(rules_refused='The PC does not take this rule. The rules did not change.', options_changed='The list of rules on the PC is new. Tap Rules again.',
                              rules_check='The enemy may have changed. Check the rules of this wave, then tap Auto.'))
        self.assertIn('rules_changed', phone_texts.STOPS)
        self.assertNotIn('rules_refused', core.PHONE)   # the copy of the app does not grow
        for row in options.TABLE:
            if row['cls'] == 'A':
                self.assertLessEqual(len(f'The PC does not take this rule: {row["title"]}. The rules did not change.'), 90)

    def test_which_refusals_are_a_sign_for_the_rules(self):
        """The questions about the enemy (the icon; the read of the arena), the echo of a stop and a `session/rules` that is refused for what the request holds take the word about the icon away and are no sign for the rules
        (NO_SIGN). Every other refusal that takes the word away is a sign."""
        self.assertEqual(set(rules.NO_SIGN), {'enemy_rule', 'read_defender', 'auto_stopped', 'rules_check', 'rules_refused', 'options_changed'})
        self.assertFalse(set(rules.NO_SIGN) & set(rules.KEEPS_WORD))
        for code in ('wave_not_same', 'enemy_bar_unreadable', 'hp_bar_ended', 'wave_step', 'result_missing', 'last_hit', 'board_changed', 'unknown_rune', 'no_plan', 'phone_state'):
            self.assertNotIn(code, (*rules.NO_SIGN, *rules.KEEPS_WORD))


class Recorded(unittest.TestCase):
    """The count of the typed commands (the table `before`), on a made-up log: the real logs are in the main folder only."""

    def test_which_typed_options_the_app_covers(self):
        with patch.object(options, 'teams', lambda: ['1-28']):
            for option in ('--first-combos=5+', '--first-combos=6', '--total-combos=max', '--first-wave-have=d,l', '--clear-all=wood', '--shield-rule=clear_none', '--max-moves=32', '--team=1-28', '--dry', '--no-final',
                           '--combo-policy=auto'):
                self.assertTrue(options.covered(option), option)
            for option in ('--first-combos=max', '--first-combos=9+', '--first-combos=3+', '--max-moves=30', '--team=1-29', '--combo-policy=off', '--use-team-ignores', '--defender=unlisted', '--arena', '--beam=800',
                           '--first-attr-combos=5+', '--start=0,0', '--clear-all=', '--sticky'):
                self.assertFalse(options.covered(option), option)
            self.assertTrue(options.covered('--first-combos=9+', loose=True))
            self.assertFalse(options.covered('--first-combos=max', loose=True))

    def test_the_commands_of_a_log(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(options, 'teams', lambda: ['1-28']):
            root = Path(tmp)
            for folder, lines in (('a/b', ['t1 | guarded spin --first-combos=5+ --dry | t1.log', 't1 | guarded spin exit 0 | do not retry automatically', 't2 | guarded spin  | t2.log',
                                           't3 | guarded spin --move-time-ms 1500 --clear-all=g | t3.log', 't4 | guarded spin --arena --first-attr-combos=5+ | t4.log', 'drag-gate-1.raw | exit=0 | ok']),
                                  ('bridge/run', ['t001 | guarded spin --combo-policy=auto | t001.log']), ('c', ['t001 | guarded spin --combo-policy=auto | t001.log'])):
                (root / folder).mkdir(parents=True)
                (root / folder / 'actions.log').write_text(''.join(f'2026-12-09T19:15:45+08:00 | {line}\n' for line in lines), encoding='utf-8')
            (root / 'c' / 'bridge.jsonl').write_text('{}\n', encoding='utf-8')   # a run folder of the service: nobody typed its lines
            found = options.commands(root)
            self.assertEqual(found, [('a/b', 't1', ['--first-combos=5+', '--dry']), ('a/b', 't2', []), ('a/b', 't3', ['--move-time-ms=1500', '--clear-all=g']), ('a/b', 't4', ['--arena', '--first-attr-combos=5+'])])
            text = options.recorded(found)
            self.assertIn('4 recorded spin.sh commands in 1 actions.log files of 1 top folders', text)
            self.assertIn('as typed: 2 (', text)
            self.assertIn('are left out: 3 (', text)
            self.assertIn('   1  --first-attr-combos', text)
        self.assertEqual(options.fields_of(['--team=1-28', '--use-team-ignores', '--arena', '--defender=unlisted', '--first-combos=5+', '--dry', '--sticky']),
                         (dict(team='1-28', use_team_ignores=True, arena=True, defender='unlisted', flags={'--first-combos': '5+'}), ['--sticky']))

    def test_the_table_of_the_plans_with_and_without_the_options(self):
        plan = lambda first, combos, moves, path: dict(code='plan', first=first, combos=combos, moves=moves, path=path)   # noqa: E731
        rows = [dict(typed=['--move-time-ms=1500'], verdict='same path', **{'with': plan(5, 6, 30, ['0,0']), 'without': plan(5, 6, 30, ['0,0'])}),
                dict(typed=['--move-time-ms=1500'], verdict='other path', **{'with': plan(5, 6, 30, ['0,0']), 'without': plan(5, 8, 44, ['1,0'])}),
                dict(typed=['--beam=800', '--max-path=16'], verdict='other answer', **{'with': dict(code='no_plan'), 'without': plan(5, 6, 30, ['0,0'])})]
        text = options.left_out_table(rows)
        self.assertIn('--move-time-ms: 2: same path 1, other path 1', text)
        self.assertIn('combos of the whole move more 1, equal 0, fewer 0', text)
        self.assertIn('median +14', text)
        self.assertIn('no_plan -> plan 1', text)


if __name__ == '__main__':
    unittest.main()
