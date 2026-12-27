"""Work order 154: the one table of the options (options.py). No service, no recording, no device: the table against the lists of rules.py, the fields of server.py and the options of spin.sh;
each choice against the rules of spin.sh (rules.check_flags); what `session/rules` takes and refuses; the line for the status bar; the count of typed commands on a made-up log.

Work order 158: the list against the reader of the app (its numbers and words are read from Options.kt); each pair of the list against the solver itself (autospin.js on a typed board); the two
rows about the path against the route limit of the tools; the page for the owner (OPTIONS-TABLE.md)."""
import itertools
import json
from pathlib import Path
import re
import subprocess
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
import route_limit  # noqa: E402
import rules  # noqa: E402
import server  # noqa: E402
import spin_one  # noqa: E402
import touch_profile  # noqa: E402

WAVE = {r['id']: r for r in options.wave_rows()}
SHIELDS = ('--first-runes', '--first-wave-have-enhanced', '--type-runes', '--equal-groups', '--most-combos')   # the rows of work order 179 (test_shield_rows.py)
OPTIONS_KT = seam.ROOT / 'android' / 'app' / 'src' / 'main' / 'kotlin' / 'dev' / 'autospinner' / 'client' / 'net' / 'Options.kt'


def values(row):
    """What a test sets in one row: each choice alone, and for a set also the whole set. (`batch`, work order 168: the choices that say in which batch the colours count: one of them behind the colours, never alone.)"""
    batch = list(row.get('batch', ()))
    alone = [c['value'] for c in row['choices'] if c['value'] not in batch]
    whole = [row['join'].join(alone)] if row['kind'] == 'set' else []
    return alone + whole + [f'{v},{when}' for v in (alone[0], *whole) for when in batch if batch]


class Classes(unittest.TestCase):
    def test_every_option_of_spin_sh_and_every_session_field_has_a_class(self):
        """A new option of spin.sh, a new flag of the service or a new field of a session start fails here until somebody classes it in options.TABLE."""
        text = (seam.SCRIPTS / 'spin.sh').read_text(encoding='utf-8')
        typed = {key for keys in re.findall(r'^\s+(--[a-z0-9|-]+)\)', text, re.M) for key in keys.split('|')}
        self.assertGreaterEqual(len(typed), 30)
        self.assertIn('--2-match', typed)   # (an option with a digit: the pattern above must see it)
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
        never = {*rules.ONE_BOARD, *rules.MECHANIC, *rules.NOT_HERE, *rules.ALWAYS, '--beam', '--max-path', '--shock-bases'} - {'--l-groups', '--shape-groups'}   # L shapes: the owner's enemy of 2026-12-26 asks for them. Auto plays such a plan (work order 174: first_live.PROVEN). T and +: he asked for them (issue #180), and Auto holds
        self.assertEqual({name: options.cls(name) for name in never if options.cls(name) != 'C'}, {})
        self.assertEqual({name for name in (*rules.FLAGS, *server.FIELDS['session/start']) if options.cls(name) == 'A'},
                         {'--first-combos', '--first-attr-combos', '--total-combos', '--first-wave-have', '--keep', '--first-wave-no', '--clear-all', '--2-match', '--convert', '--shield-rule', '--l-groups', '--shape-groups', '--overlay',
                          '--move-time-ms', *SHIELDS, 'team', 'speed', 'hp_floor'})   # (the five of work order 179: the owner asked for them, issue #183, and Auto holds)
        self.assertEqual(options.cls('use_team_ignores'), 'B')
        self.assertEqual([(r['id'], r['group']) for r in options.wave_rows(turned_runes=True) if r['group'] != 'enemy'], [('--2-match', 'team'), ('--convert', 'team'), ('--move-time-ms', 'path')])   # the rules that are not about the enemy: what the team can do, and the one that only makes the path shorter (`PathRows`)

    def test_each_row_says_what_it_does_and_why_the_panel_does_not_have_it(self):
        """Work order 158: the page for the owner. A new option needs its words, and the place that brings it."""
        for row in options.TABLE:
            with self.subTest(row['id']):
                self.assertRegex(row['does'], r'^[A-Z`].*[.)]$')
                self.assertRegex(row['why'], r'^[A-Z`].*[^.]$')   # the page writes the full stop
                self.assertEqual('comes' in row, row['id'] not in [r['id'] for r in options.wave_rows(**SAYS_LONG)])
                if 'comes' in row:
                    self.assertIn(row['comes'], options.COMES)
                    self.assertFalse(row['cls'] == 'B' and row['comes'] == 'never', row)   # B is `later`
        self.assertEqual({row['comes'] for row in options.TABLE if 'comes' in row}, set(options.COMES))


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
        self.assertFalse([pair for pair in (*options.NOT_TOGETHER, *options.ALONE) if '--overlay' in pair['ids']])
        for name, value in (('--l-groups', '3'), ('--l-groups', '2,d'), ('--squares', '3,a'), ('--colour-runes', 'f,6')):
            flags = {name: value, '--overlay': 'grid'}
            self.assertEqual(rules.check_flags(flags), flags)
            with self.assertRaisesRegex(ValueError, 'solved alone'):   # the rule of a mechanic target stays for every other option
                rules.check_flags(dict(flags, **{'--first-combos': '5+'}))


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
                self.assertIn(entry['group'], ('enemy', 'path', 'team'))
                if entry['kind'] == 'set':
                    self.assertEqual((entry['join'], {frozenset(c) for c in entry['choices']}), (',', {frozenset(('value', 'label'))}))
                    self.assertTrue(entry['short'])
                else:
                    self.assertEqual(entry['kind'], 'one')
                    self.assertNotIn('short', entry)
                    self.assertTrue(all(set(c) - {'part'} == {'value', 'label', 'short'} for c in entry['choices']), entry)
                texts = [entry['title'], entry.get('short', ''), *(t for c in entry['choices'] for t in (c['label'], c.get('short', ''), c.get('part', '')))]
                self.assertEqual([t for t in texts if '--' in t or '_' in t or len(t) > 31], [])   # words for the owner: no option name in a text. 31: the refusal that names a title has 90 characters at most
                self.assertEqual(len({c['value'] for c in entry['choices']}), len(entry['choices']))
        self.assertEqual(found['wave'][0]['choices'][1], dict(value='5+', label='5', part='at least', short='first 5+'))   # the example of the design, section 4.2
        self.assertEqual([c['value'] for c in found['wave'][0]['choices'][:8]], ['4+', '5+', '6+', '7+', '8+', '9+', '10+', 'max'])   # `10+`: the icon `>=10` of the owner's battle of 2026-12-26 (work order 168)
        self.assertEqual(found['wave'][0]['choices'][10], dict(value='5', label='5', part='exactly', short='first =5'))
        self.assertLess(len(json.dumps(found)), 10_000)
        self.assertEqual(json.loads(json.dumps(found)), found)

    def test_the_version_changes_with_the_list(self):
        base = options.listing('full', ['1-28'])['version']
        self.assertEqual(options.listing('full', ['1-28'])['version'], base)
        self.assertNotEqual(options.listing('full', [])['version'], base)          # a team that the service does not accept any more
        self.assertNotEqual(options.listing('fast', ['1-28'])['version'], base)
        other = tuple(dict(r, title='Combos in the first batch') if r['id'] == '--first-combos' else r for r in options.TABLE)
        with patch.object(options, 'TABLE', other):
            self.assertNotEqual(options.listing('full', ['1-28'])['version'], base)   # a title
        fewer = tuple(dict(r, choices=r['choices'][:-1]) if r['id'] == '--move-time-ms' else r for r in options.TABLE)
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


class Broken(Exception):
    """The app takes an answer for no list of the service: no session starts."""


BEFORE = dict(MOST_LINES=12, MOST_KEYS=8, MOST_TITLE=60, MOST_LABEL=40), ['one', 'set'], ['same_value', 'both']   # `reader` of each app from before work order 173
TURNED = dict(BEFORE[0], MOST_LINES=14, MOST_NUMBER=99), ['one', 'set', 'number'], ['same_value', 'both']   # of the installed app of 2026-12-27 (186c26f2)
LONG = dict(TURNED[0], MOST_LINES=40), ['one', 'set', 'number', 'picks'], ['same_value', 'both']   # of the app whose panel scrolls (work order 178)
SAYS_TURNED, SAYS_LONG = dict(twos_stay=True, turned_runes=True), dict(twos_stay=True, turned_runes=True, long_list=True)   # what the two say at `options?...` and at the session start (Bridge.kt)


def reader():
    """(the numbers, the words of `kind`, the words of `rule`) that the app of this tree knows, read from Options.kt: a change of the app is seen here."""
    source = OPTIONS_KT.read_text(encoding='utf-8')
    numbers = {name: int(value) for name, value in re.findall(r'const val (MOST_[A-Z]+) = (\d+)', source)}
    words = [re.findall(r'"(\w+)" -> (?:true|false)', part) for part in re.findall(r'when \((?:e|p)\.text\("(?:kind|rule)"\)\) \{(.*?)\}', source, re.S)]
    return numbers, words[0], words[1]


def knows():
    """What the app of this tree says: the word `long_list` when its Options.kt knows the kind `picks`. So the tests hold before and after the join with the app of work order 178."""
    return SAYS_LONG if 'picks' in reader()[1] else SAYS_TURNED


def read_as_the_app(answer, app=None):
    """The rules of `Options.of` (Options.kt) for the ANSWER of GET /v1/options, as Python: [(title, [lines of labels])] of its rows, or Broken. Its numbers and words are those of the Kotlin file
    (`reader`), or those of another APP. The real class of the app read the real list too, outside of this test (REPORT.md, work order 158)."""
    most, kinds, pair_rules = app or reader()

    def need(true, why):
        if not true:
            raise Broken(why)

    def text(of, name, longest=None):
        value = of.get(name)
        need(isinstance(value, str), f'`{name}` is missing or has another type')
        if longest is not None:
            value = ' '.join(value.split())
            need(0 < len(value) <= longest, f'`{name}` is empty or too long')
        return value
    need(answer.get('service') == 'bridge' and answer.get('protocol') == 1, 'another service or protocol')
    found = answer['options']
    text(found, 'version', 64)
    rows = []
    for entry in found['wave']:
        need(entry.get('kind') in kinds, '`kind` is not one that the app knows')
        join, numbers = text(entry, 'join') if entry['kind'] != 'one' else None, []
        need(join != '', '`join` is empty')
        if entry['kind'] == 'number':
            need(all(type(entry.get(name)) is int for name in ('least', 'most', 'begin')) and 0 <= entry['least'] <= entry['begin'] <= entry['most'] <= most['MOST_NUMBER'], 'the number of a row is out of range')
            numbers = [f'{text(entry, "before")}{n}' for n in range(entry['least'], entry['most'] + 1)]
            need(not any(join in value for value in numbers), 'the number of a row has the `join` in it')
        values, lines = [], []
        for c in entry['choices']:
            values.append(text(c, 'value'))
            label, part = text(c, 'label', most['MOST_LABEL']), None if c.get('part') is None else text(c, 'part', most['MOST_LABEL'])
            need(c.get('short') is None or isinstance(c['short'], str), '`short` is no text')
            if not lines or lines[-1][0] != part:
                lines.append((part, []))
            lines[-1][1].append(label)
        if entry['kind'] == 'picks':   # `picks` of Options.kt: the first group is the head, each other one begins with a value of its own or is free, and the choices stand in the order of the groups
            picks = entry.get('picks')
            need(isinstance(picks, list) and picks and len({text(p, 'id') for p in picks}) == len(picks), 'the groups of a row')
            for n, p in enumerate(picks):
                begin, free, mine = p.get('begin'), p.get('free') is True, [c['value'] for c in entry['choices'] if text(c, 'pick') == p['id']]
                need((begin is None and not free) if n == 0 else (begin is not None) != free, 'a group of choices must be the head, begin with a value or be free')
                need(mine and (begin is None or begin in mine), 'a group has no choice, or it begins with a value that it does not have')
            need([c['value'] for p in picks for c in entry['choices'] if c['pick'] == p['id']] == values, 'the choices of a row do not stand in the order of its groups')
        if numbers:   # one line: NumberRow.kt
            lines = [(None, ['\u2212', str(entry['begin']), '+', *(label for _, labels in lines for label in labels)])]
        need((values or numbers) and len(set(values + numbers)) == len(values + numbers) and all(values) and not (join and any(join in v for v in values)), 'the choices of a row are not distinct values')
        need(all(len(labels) <= most['MOST_KEYS'] for _, labels in lines), 'a row has more choices than the panel can show')
        need(text(entry, 'id') != '' and (entry.get('short') is None or isinstance(entry['short'], str)), '`id` is empty')
        rows.append((entry['id'], text(entry, 'title', most['MOST_TITLE']), lines))
    need(len({name for name, *_ in rows}) == len(rows), 'two rows of the list have one name')
    need(sum(len(lines) for *_, lines in rows) <= most['MOST_LINES'], 'the list has more rows than the panel can show')
    for pair in found.get('not_together') or []:
        need(len(pair['ids']) == 2 and pair['ids'][0] != pair['ids'][1], '`not_together` is no pair')
        need(pair.get('rule') in pair_rules, '`not_together` has another rule')
    need(found.get('presets') is None or isinstance(found['presets'], list), '`presets` is no list')
    return rows


class App(unittest.TestCase):
    """Work order 158: the app on the phone of the owner ends EACH start with a list that breaks one of its bounds or that has a form it does not know."""

    def answer(self, change=lambda found: None, says=SAYS_LONG):
        found = json.loads(json.dumps(options.listing(**says)))
        change(found)
        return dict(service='bridge', protocol=1, options=found)

    def test_the_app_of_this_tree_takes_the_list(self):
        self.assertIn(reader(), (TURNED, LONG))   # the app of work order 173, or the one of 178. Another number: look at the list and at the words of the page
        for app, says, lines_ in ((None, knows(), None), (TURNED, SAYS_TURNED, 14), (LONG, SAYS_LONG, 22)):
            rows = read_as_the_app(self.answer(says=says), app)
            self.assertEqual([(name, title, lines) for name, title, lines in rows], [(r['id'], r['title'], options.keys(r)) for r in options.wave_rows(**says)])   # `keys`, the lines of the page, are the lines of the panel
            self.assertIn(sum(len(lines) for *_, lines in rows), (lines_,) if lines_ else (14, 22))   # 14 of 14: no line was free in the list of the installed app. 22 of 40: the shapes have a line for the rune type, and the five shields of work order 179 have seven
            self.assertLessEqual(max(len(labels) for *_, lines in rows for _, labels in lines), 8)

    def test_an_app_of_before_takes_its_list_and_not_the_new_one(self):
        """Each app asks for the list that it can show. An app from before work order 173 has 12 lines and knows no number, the installed one of 2026-12-27 has 14 and knows no groups of keys."""
        for says in ({}, dict(twos_stay=True)):
            for app in (BEFORE, TURNED, LONG):   # (and a newer app takes them, from a service of before)
                rows = read_as_the_app(self.answer(says=says), app)
                self.assertEqual([(name, title, lines) for name, title, lines in rows], [(r['id'], r['title'], options.keys(r)) for r in options.wave_rows(**says)])
                self.assertEqual(sum(len(lines) for *_, lines in rows), 12)
        read_as_the_app(self.answer(says=SAYS_TURNED), LONG)
        for app, says in ((BEFORE, SAYS_TURNED), (BEFORE, SAYS_LONG), (TURNED, SAYS_LONG)):
            with self.assertRaises(Broken):
                read_as_the_app(self.answer(says=says), app)

    def test_each_label_fits_its_key(self):
        """RulesView.kt: a line has 800 pixels for its keys (1080 less the lamp and a title of 230), a key loses 20 of them to margins, and its text has two lines of 20 pixels or more: about 11 pixels
        for a sign. A longer label would lose its end."""
        for name, _, lines in read_as_the_app(self.answer(), LONG):
            for _, labels in lines:
                room = (800 // len(labels) - 20) // 11
                for label in labels:
                    rows = ['']
                    for word in label.split():
                        rows = [*rows[:-1], f'{rows[-1]} {word}'.strip()] if len(f'{rows[-1]} {word}'.strip()) <= room else [*rows, word]
                    self.assertTrue(len([r for r in rows if r]) <= 2 and max(map(len, rows)) <= room, (name, label, room))

    def test_what_the_app_does_not_take(self):
        """The reader of this file refuses what Options.kt refuses (OptionsTest.kt of the app has the same cases): else the test above would say nothing."""
        def last(found, **more):
            found['wave'][-1].update(more)

        def number(found):
            return next(row for row in found['wave'] if row['kind'] == 'number')

        def picks(found, at=None, **more):
            row = next(row for row in found['wave'] if row['kind'] == 'picks')
            (row if at is None else row['picks'][at]).update(more)
            return row
        cases = {
            'a line too many': lambda found: found['wave'].extend([dict(found['wave'][3], id=f'--one-more-{n}') for n in range(19)]),
            'groups without a list': lambda found: picks(found).pop('picks'),
            'a head that is free': lambda found: picks(found, 0, free=True),
            'a head that begins with a value': lambda found: picks(found, 0, begin='L'),
            'a group that is free and begins': lambda found: picks(found, 1, free=True),
            'a group that is neither': lambda found: picks(found, 2, free=False),
            'a group that begins with a value of another one': lambda found: picks(found, 1, begin='w'),
            'a choice of no group': lambda found: picks(found)['choices'][0].update(pick='colour'),
            'a choice without its group': lambda found: picks(found)['choices'][0].pop('pick'),
            'the choices of a group not together': lambda found: picks(found)['choices'].reverse(),
            'groups without their join': lambda found: picks(found).pop('join'),
            'a ninth key in a line': lambda found: next(r for r in found['wave'] if r['id'] == '--move-time-ms')['choices'].append(dict(value='4900', label='4.9 s', short='time 4.9 s')),
            'a kind that the app does not know': lambda found: last(found, kind='stepper'),
            'a number without its range': lambda found: number(found).pop('most'),
            'a number that begins outside of its range': lambda found: number(found).update(begin=31),
            'a number with three digits': lambda found: number(found).update(most=100),
            'a number without its join': lambda found: number(found).pop('join'),
            'a number with the join in it': lambda found: number(found).update(before='start,'),
            'a choice that is a number of the row': lambda found: number(found)['choices'].append(dict(value='start:7', label='7')),
            'six choices behind a number': lambda found: number(found)['choices'].extend([dict(value=f'v{n}', label='x') for n in range(5)]),
            'a rule of a pair that the app does not know': lambda found: found['not_together'].append(dict(ids=['--first-combos', '--total-combos'], rule='value', phone='x')),
            'a label too long': lambda found: found['wave'][0]['choices'][0].update(label='x' * 41),
            'an empty label': lambda found: found['wave'][0]['choices'][0].update(label=' '),
            'a title too long': lambda found: last(found, title='x' * 61),
            'one value two times': lambda found: found['wave'][0]['choices'][0].update(value='5+'),
            'a value that is no text': lambda found: found['wave'][0]['choices'][0].update(value=3),
            'a set without its join': lambda found: found['wave'][3].pop('join'),
            'a value that holds the join': lambda found: found['wave'][3]['choices'][0].update(value='w,f'),
            'two rows with one name': lambda found: last(found, id='--first-combos'),
            'no version': lambda found: found.update(version=''),
        }
        for name, change in cases.items():
            with self.subTest(name):
                with self.assertRaises(Broken):
                    read_as_the_app(self.answer(change), LONG)
        read_as_the_app(self.answer(lambda found: found['wave'].extend([dict(found['wave'][3], id=f'--one-more-{n}') for n in range(18)])), LONG)   # 40 lines: the control
        with self.assertRaises(Broken):   # a part between two lines of another one makes two lines more: 16 in the panel of 14
            read_as_the_app(self.answer(lambda found: found['wave'][2]['choices'].insert(3, dict(value='77+', label='77', part='between', short='x')), SAYS_TURNED), TURNED)


class Choices(unittest.TestCase):
    def test_each_choice_each_set_of_one_value_and_each_full_set_pass_the_rules_of_spin_sh(self):
        for row in WAVE.values():
            for value in values(row):
                self.assertEqual(rules.check_flags({row['id']: value}), {row['id']: value})
                self.assertEqual(options.check({row['id']: value}), {row['id']: value})
        whole = {'--first-combos': '8', '--first-attr-combos': '7+', '--total-combos': 'max', '--first-wave-have': 'w,f,g,l,d,h', '--clear-all': 'w,f,g,l,d,h', '--shield-rule': 'keep:6',
                 '--2-match': 'w,f,g,l,d,h,later', '--overlay': 'grid', '--move-time-ms': '4500'}
        self.assertEqual(options.check(whole), whole)   # one value in each row (not the row `Never clear`, which shares its colours with two rows, and not the L shapes, which go alone)
        self.assertEqual({*whole, '--keep', '--l-groups'}, set(WAVE))
        for keep in ('g,l', 'g,l,first'):
            self.assertEqual(options.check({'--first-wave-have': 'w,f', '--keep': keep, '--clear-all': 'd,h'}), {'--first-wave-have': 'w,f', '--keep': keep, '--clear-all': 'd,h'})
        self.assertEqual(options.check({}), {})

    def test_each_pair_of_not_together_is_refused_and_no_other_pair_is(self):
        """Each value of a row beside each value of each other row. One pair of values the list cannot say (options.ALONE): `max` of the first row beside a number for the whole move."""
        named = {frozenset(pair['ids']): pair for pair in options.NOT_TOGETHER if WAVE.keys() >= set(pair['ids'])}   # (the pairs with the rows of work orders 173 and 177: test_turned_row.py, test_not_first.py)
        self.assertEqual(len(named), 10)
        refused, unsaid = set(), set()
        for one, two in itertools.combinations(WAVE.values(), 2):
            pair = named.get(frozenset((one['id'], two['id'])))
            for a, b in itertools.product(values(one), values(two)):
                flags = {one['id']: a, two['id']: b}
                broken = pair is not None and (pair['rule'] == 'both' or bool(set(a.split(',')) & set(b.split(','))))
                try:
                    self.assertEqual(options.check(flags), flags)
                    self.assertFalse(broken, flags)
                    self.assertEqual(rules.check_flags(flags), flags)
                except options.NotTaken as error:
                    phone = pair['phone'] if broken else options.ALONE[0]['phone']
                    self.assertEqual(error.option, pair['ids'][0] if broken else '--first-combos')
                    self.assertIn(phone, error.text)
                    self.assertEqual(phone_texts.own('rules_refused', f'{error.text}. Nothing changed'), phone)   # what the bar says: the words of the pair, and not only the title of a row
                    (refused if broken else unsaid).add(frozenset(flags) if broken else (a, two['id'], b))
        self.assertEqual(refused, set(named))
        self.assertEqual(unsaid, {('max', '--total-combos', value) for value in values(WAVE['--total-combos'])})   # the panel lets the user mark these, and the service refuses them
        for pair in options.NOT_TOGETHER:
            self.assertTrue(pair['rule'] == 'both' or all(options.row(name)['kind'] == 'set' or name == '--type-runes' for name in pair['ids']))
        newest = [r['id'] for r in options.wave_rows(**SAYS_LONG) if r['id'] not in ('--shape-groups', '--overlay', '--move-time-ms')]
        self.assertEqual([pair['ids'][1] for pair in options.NOT_TOGETHER if '--l-groups' in pair['ids']], [name for name in newest if name not in SHIELDS])   # L shapes: each row but two (no list has that row and one of work order 179)
        self.assertEqual([pair['ids'][1] for pair in options.NOT_TOGETHER if '--shape-groups' in pair['ids']], newest)   # and so for the row of the three shapes (test_shape_row.py)
        for pair in (*options.NOT_TOGETHER, *options.ALONE):
            self.assertLessEqual(len(pair['phone']), 90)

    def test_l_shapes_go_with_the_move_time_and_the_green_grid_only(self):
        """phone/mech-mode.js takes a path cap beside L groups and nothing else (`--overlay` never reaches the solver: spin_one.take_overlay, work order 164). rules.WITH_MECHANIC and spin.sh let --shield-rule through too, and the solver then refuses each board."""
        beside = {name for name in WAVE if name != '--l-groups' and not any({'--l-groups', name} == set(pair['ids']) for pair in options.NOT_TOGETHER)}
        self.assertEqual(beside, {'--move-time-ms', '--overlay'})
        self.assertEqual(options.check({'--l-groups': '3', '--move-time-ms': '4000'}), {'--l-groups': '3', '--move-time-ms': '4000'})
        self.assertEqual(options.check({'--l-groups': '3', '--overlay': 'grid'}), {'--l-groups': '3', '--overlay': 'grid'})   # what the owner's enemy of 2026-12-26 asks for
        for other in ({'--shield-rule': 'keep_one'}, {'--clear-all': 'd'}, {'--total-combos': 'max'}, {'--2-match': 'h'}):
            with self.assertRaises(options.NotTaken) as refused:
                options.check({'--l-groups': '3', **other})
            self.assertEqual(phone_texts.own('rules_refused', f'{refused.exception.text}. Nothing changed'), 'L shapes go alone: clear the other rules first.')

    def test_the_solver_refuses_each_pair_by_itself(self):
        """Work order 158: a pair of the list is what the solver refuses on each board, before any search: nothing that it could play is taken away. autospin.js on a typed board, dry."""
        def solver(flags):
            done = subprocess.run(['node', str(seam.ROOT / 'phone' / 'autospin.js'), '--board', str(board), '--dry', '--search-states=20000', *(f'{k}={v}' for k, v in flags.items())],
                                  capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=120)
            stop = re.search(r'^\[TOS\] ABORT=(\S+)', done.stdout, re.M)
            return stop[1] if stop else 'a plan' if '[TOS] DRY_RUN=1' in done.stdout else done.stdout[-300:] + done.stderr[-300:]
        stops = {('--first-wave-have', '--first-wave-no'): 'first-wave-have-conflict', ('--clear-all', '--first-wave-no'): 'first-wave-no-conflict',   # `Never clear` with `1st only` (rules.typed), and the row of order 177
                 ('--first-wave-have-enhanced', '--first-wave-no'): 'first-wave-have-enhanced-conflict', ('--equal-groups', '--first-wave-no'): 'demand-conflict', ('--equal-groups', '--keep'): 'demand-conflict',
                 ('--type-runes', '--keep'): 'demand-conflict'}   # work order 179
        some = {'--convert': 'start:5', '--first-runes': '13', '--most-combos': '4', '--type-runes': 'w,5', '--equal-groups': 'w,f'}   # a value of a row that is no single choice
        with tempfile.TemporaryDirectory() as tmp:
            board = Path(tmp) / 'board.txt'
            board.write_text('w f g l d h\nw f g l d h\nh w f g l d\nd h w f g l\nl d h w f g\n', encoding='utf-8')
            for pair in options.NOT_TOGETHER:
                one, two = pair['ids']
                with self.subTest(pair['ids']):
                    if one == '--first-runes':   # work order 61: the rules of spin.sh and of the service refuse it (the solver would leave the number of combos out)
                        with self.assertRaisesRegex(ValueError, 'cannot go with'):
                            rules.check_flags({one: '13', two: '5+'})
                    elif pair['rule'] == 'both' and one == '--first-wave-have-enhanced':
                        self.assertEqual(solver({one: 'w', two: some[two]}), 'convert-combined')
                    elif pair['rule'] == 'both':
                        self.assertEqual(solver({one: 'T,1' if one == '--shape-groups' else '1', two: some.get(two) or values(options.row(two))[0]}), 'mech-combined')
                    elif pair['ids'] == options.ONE_PLACE:   # the one pair that the solver plays (work order 177): only the panel has one place for a colour
                        self.assertEqual((solver({one: 'w', two: 'w'}), solver({one: 'w', two: 'h'})), ('a plan', 'a plan'))
                    else:
                        self.assertEqual(solver({one: some.get(one, 'w'), two: 'w'}), stops.get((one, two), 'keep-conflict'))
                        self.assertNotRegex(solver({one: some.get(one, 'w'), two: 'h'}), 'conflict')   # another colour: the solver looks for a path
            self.assertEqual([(pair['ids'], pair['value']) for pair in options.ALONE], [(['--first-combos', '--total-combos'], 'max'), (['--first-combos', '--most-combos'], 'max'), (['--total-combos', '--most-combos'], 'max')])
            for value in ('5+', 'max'):
                self.assertEqual(solver({'--first-combos': 'max', '--total-combos': value}), 'total-combos-unsupported')
            for name in ('--first-combos', '--total-combos'):   # work order 179: and a number above it, which `apart` refuses too
                self.assertEqual((solver({name: 'max', '--most-combos': '4'}), solver({name: '5+', '--most-combos': '4'}), solver({name: '2+', '--most-combos': '4'})), ('most-combos-count', 'most-combos-count', 'a plan'))
            self.assertEqual(solver({'--first-combos': '4+', '--total-combos': '5+'}), 'a plan')   # so neither `both` nor `same_value` would be right for these two rows

    def test_what_session_rules_does_not_take(self):
        cases = {
            'an option that names cells': [{name: '0,0'} for name in rules.ONE_BOARD],
            'a mechanic': [{'--squares': '3,w'}, {'--colour-runes': 'w,5'}],
            'an option that the service does not take': [{name: ''} for name in (*rules.NOT_HERE, *rules.ALWAYS)],
            'a search internal': [{'--beam': '800'}, {'--max-path': '22'}],
            'class B': [{'--max-moves': '32'}, {'--2-match-when': 'first'}, {'--first-wave-no': 'f'}, {'--prefer': 'f'}, {'--first-runes': '9+'}, {'--combo-policy': 'off'}, {'--stop-rows': '0'}, {'--first-wave-have-enhanced': 'l'}],
            'a field of a session': [{'--team': '1-28'}, {'team': '1-28'}, {'speed': 'fast'}, {'hp_floor': '50'}, {'--use-team-ignores': ''}, {'--defender': 'unlisted'}, {'--arena': ''}],
            'no option at all': [{'first-combos': '5+'}, {'--first-combos ': '5+'}, {'': '5+'}, {'--search-ms': '9'}],
            'a value outside the choices': [{'--first-combos': v} for v in ('11+', '3+', '2+', '2', '11', '05+', '5 +', '')] + [{'--first-attr-combos': v} for v in ('max', '3+', '8+', '3', '8')]
                                           + [{'--total-combos': v} for v in ('4+', '11+', '6')] + [{'--shield-rule': v} for v in ('keep:0', 'keep:1', 'keep:7', 'keep:10', 'keep')] + [{'--l-groups': v} for v in ('0', '4', '3,w')]
                                           + [{'--move-time-ms': v} for v in ('5000', '5500', '10000', '500', '1.5')],
            'a set that is not the choices in the order of the list': [{name: v} for name in ('--clear-all', '--2-match', '--keep') for v in ('f,w', 'w,w', '', 'w,', ',w', 'fire', 'w,x', 'w f', 'W')],
        }
        for name, sets in cases.items():
            for flags in sets:
                with self.subTest(name, flags=flags):
                    with self.assertRaises(options.NotTaken) as refused:
                        options.check(flags)
                    self.assertEqual(refused.exception.option, next(iter(flags)))
                    with self.assertRaises(options.NotTaken):   # and a good rule beside it does not help: all or nothing
                        options.check({'--overlay': 'grid', **flags})
        for flags in (None, [], 'flags', {'--first-combos': 5}, {'--first-combos': None}, {'--first-combos': ['5+']}, {'-' * 41: '5'}, {'--first-combos': '5' * 81}):   # no object of texts: status 400, not a refusal
            with self.assertRaises(ValueError):
                options.check(flags)

    def test_the_two_keys_of_the_batch(self):
        """Work order 168: `1st only` and `not 1st` in the row of the colours. The list of the app cannot forbid a pair inside one row, so the service refuses, with words of its own: the two together, and one
        of them without a colour. The value goes to the tools as the two options of spin.sh."""
        for value, phone in (('h,first,later', "Take '1st only' or 'not 1st', not both."), ('first,later', "Take '1st only' or 'not 1st', not both."),
                             ('first', "Mark the colours too: '1st only' and 'not 1st' say only in which batch."), ('later', "Mark the colours too: '1st only' and 'not 1st' say only in which batch.")):
            with self.subTest(value), self.assertRaises(options.NotTaken) as refused:
                options.check({'--2-match': value})
            self.assertEqual((refused.exception.option, phone_texts.own('rules_refused', f'{refused.exception.text}. Nothing changed')), ('--2-match', phone))
            self.assertLessEqual(len(phone), 90)
        for value, given in (('h', {'--2-match': 'h'}), ('w,h,first', {'--2-match': 'w,h', '--2-match-when': 'first'}), ('w,h,later', {'--2-match': 'w,h', '--2-match-when': 'later'})):
            self.assertEqual(options.check({'--2-match': value, '--total-combos': '10+'}), {'--2-match': value, '--total-combos': '10+'})
            self.assertEqual(rules.typed({'--2-match': value, '--total-combos': '10+'}), dict(given, **{'--total-combos': '10+'}))
            self.assertEqual(rules.check_flags(given), {'--2-match': value})   # the form of spin.sh, from a call of before: the service keeps one form
            self.assertEqual(rules.check_flags({'--2-match': value}), {'--2-match': value})
        self.assertEqual(rules.check_flags({'--2-match': 'h', '--2-match-when': 'all'}), {'--2-match': 'h'})
        for wrong in ({'--2-match-when': 'first'}, {'--2-match-when': 'all'}, {'--2-match': 'h,first', '--2-match-when': 'first'}, {'--2-match': 'h', '--2-match-when': 'second'}, {'--2-match': 'h,all'}, {'--2-match': 'first'}):
            with self.subTest(wrong), self.assertRaises(ValueError):
                rules.check_flags(wrong)
        for wrong, phone in (('first', "Mark the colours too: '1st only' says only in which batch."),):   # work order 170: the row `Never clear` has one such key
            with self.assertRaises(options.NotTaken) as refused:
                options.check({'--keep': wrong})
            self.assertEqual((refused.exception.option, phone_texts.own('rules_refused', f'{refused.exception.text}. Nothing changed')), ('--keep', phone))
        for wrong in ('first,f', 'f,later', 'f,first,first'):
            with self.assertRaises(options.NotTaken):
                options.check({'--keep': wrong})
        self.assertEqual(options.keys(WAVE['--2-match']), [(None, ['\u6c34', '\u706b', '\u6728', '\u5149', '\u6697', '\u5fc3', '1st only', 'not 1st'])])   # one line of 8 keys: the words of the order (`1st batch only`) have no room in one of them

    def test_the_row_never_clear(self):
        """Work order 170 (issue #157): six colours and `1st only`. Without the key the colours stay in the whole move (`--keep` of spin.sh), with it in the first batch (`--first-wave-no`, the rule of before). Nothing
        blocks all six. A call of before with `--first-wave-no` gets its flags back as it sent them (the app compares the two), and what the service offers has the form of the row."""
        row = next(r for r in options.listing('full', [])['wave'] if r['id'] == '--keep')
        self.assertEqual((row['title'], row['group'], row['kind'], row['short'], [c['value'] for c in row['choices']], row['choices'][-1]['label']), ('Never clear', 'enemy', 'set', 'keep', [*'wfgldh', 'first'], '1st only'))
        self.assertNotIn('--first-wave-no', {r['id'] for r in options.listing('full', [])['wave']})
        six = 'w,f,g,l,d,h'
        for flags, typed in (({'--keep': 'f'}, {'--keep': 'f'}), ({'--keep': 'w,f,first'}, {'--first-wave-no': 'w,f'}), ({'--keep': six}, {'--keep': six}),
                             ({'--keep': f'{six},first'}, {'--keep': six}),   # nothing clears in the first batch: then nothing clears at all
                             ({'--keep': 'f,first', '--2-match': 'h,first'}, {'--first-wave-no': 'f', '--2-match': 'h', '--2-match-when': 'first'})):
            self.assertEqual(options.check(flags), flags)
            self.assertEqual(rules.typed(flags), typed)
        for flags, typed in (({'--first-wave-no': 'dark'}, {'--first-wave-no': 'dark'}), ({'--keep': 'f', '--first-wave-no': 'd'}, {'--keep': 'f', '--first-wave-no': 'd'}),
                             ({'--keep': 'f,first', '--first-wave-no': 'dark,fire'}, {'--first-wave-no': 'f,d'}), ({'--first-wave-no': 'd', '--keep': 'f,first'}, {'--first-wave-no': 'd,f'})):
            self.assertEqual(rules.check_flags(flags), flags)   # calls of before: as they were sent
            self.assertEqual(rules.typed(flags), typed)
        self.assertEqual(rules.offer({'--first-wave-no': 'd', '--total-combos': '5+'}), {'--keep': 'd,first', '--total-combos': '5+'})
        for wrong in ({'--keep': 'first'}, {'--keep': ''}, {'--keep': 'f,later'}, {'--keep': 'x'}, {'--keep': 'f', '--l-groups': '2'}):
            with self.subTest(wrong), self.assertRaises(ValueError):
                rules.check_flags(wrong)

    def test_the_row_clear_a_colour(self):
        """Work order 170 (issue #158): six colours and `most`. Without the key ALL runes of the colours clear in the first batch (`--clear-all`, the rule of before), with it as many as possible (`--prefer`, a wish)."""
        row = next(r for r in options.listing('full', [])['wave'] if r['id'] == '--clear-all')
        self.assertEqual((row['title'], row['group'], row['kind'], row['short'], [c['value'] for c in row['choices']], row['choices'][-1]['label']), ('Clear a colour', 'enemy', 'set', 'every', [*'wfgldh', 'most'], 'most'))
        six = 'w,f,g,l,d,h'
        for flags, typed in (({'--clear-all': 'w,f'}, {'--clear-all': 'w,f'}), ({'--clear-all': 'w,f,most'}, {'--prefer': 'w,f'}), ({'--clear-all': f'{six},most'}, {'--prefer': six}),
                             ({'--clear-all': 'w,most', '--keep': 'f', '--first-combos': '5+'}, {'--prefer': 'w', '--keep': 'f', '--first-combos': '5+'}), ({'--clear-all': 'w,most', '--first-wave-have': 'w,f'}, {'--prefer': 'w', '--first-wave-have': 'w,f'})):
            self.assertEqual(options.check(flags), flags)
            self.assertEqual(rules.typed(flags), typed)
        self.assertEqual(rules.check_flags({'--prefer': 'dark'}), {'--prefer': 'dark'})   # a call with the option of spin.sh: as it was sent
        self.assertEqual(rules.typed({'--prefer': 'w', '--clear-all': 'f,most'}), {'--prefer': 'w,f'})
        for both in ({'--prefer': 'w,f', '--clear-all': 'd'}, {'--clear-all': 'd', '--prefer': 'w,f'}, {'--keep': 'l', '--first-wave-no': 'd'}, {'--first-wave-no': 'd', '--keep': 'l'}):
            self.assertEqual(rules.offer(both), both)   # a row has one value: no demand is lost
        self.assertEqual(rules.offer({'--prefer': 'w,f', '--first-wave-no': 'd', '--first-combos': '5+'}), {'--clear-all': 'w,f,most', '--keep': 'd,first', '--first-combos': '5+'})
        self.assertFalse(rules.covers({'--clear-all': 'f,most'}, ['--clear-all=f']))   # a wish does not hold the demand of an enemy
        self.assertTrue(rules.covers({'--clear-all': 'f'}, ['--clear-all=f']))
        for wrong, phone in (({'--clear-all': 'most'}, "Mark the colours too: 'most' says only how many runes of them."), ({'--clear-all': 'w,f,most', '--keep': 'f'}, "One colour cannot be in 'Clear a colour' and in 'Never clear'."),
                             ({'--clear-all': 'w,f', '--keep': 'f,first'}, "One colour cannot be in 'Clear a colour' and in 'Never clear'.")):
            with self.subTest(wrong), self.assertRaises(options.NotTaken) as refused:
                options.check(wrong)
            self.assertEqual((refused.exception.option, phone_texts.own('rules_refused', f'{refused.exception.text}. Nothing changed')), ('--clear-all', phone))
        self.assertEqual([options.line(f) for f in ({'--clear-all': 'w,f'}, {'--clear-all': 'w,f,most'}, {'--prefer': 'f'}, {'--clear-all': f'{six},most'})], ['every: \u6c34\u706b', 'most: \u6c34\u706b', 'most: \u706b', 'most: all 6'])

    def test_a_set_that_the_rules_of_spin_sh_refuse_is_not_taken(self):
        with patch.object(rules, 'check_flags', side_effect=ValueError('flags: --2-match cannot go with the weather')):
            with self.assertRaises(options.NotTaken) as refused:
                options.check({'--2-match': 'h'})
        self.assertEqual(refused.exception.option, '--2-match')


def room(text):
    """The width of TEXT in letters: a Chinese sign is as wide as two of them (review 169, L1)."""
    return sum(2 if ord(c) > 0x2e80 else 1 for c in text)


class Words(unittest.TestCase):
    """Work order 166 (review 158): what the panel and the page say is true for the solver."""
    def test_the_row_of_the_l_shapes_says_why_its_keys_can_be_grey(self):
        """M2: the owner had `first 8+` on this wave, and the row that he waited for looked dead. The app writes a reason only for a pair that is already set, so the title says it."""
        self.assertEqual(WAVE['--l-groups']['title'], 'L shapes alone, 1st batch')
        self.assertLessEqual(len(WAVE['--l-groups']['title']), 31)
        self.assertIn('its keys are grey (clear the others first)', options.row('--l-groups')['why'])

    def test_the_advice_about_the_path_beside_the_l_shapes(self):
        """L3: 120 random boards with runes for three L shapes: 117 found with no limit, 114 with 2.5 s (57 steps), 97 with 2 s (45), 40 with 1.5 s (32)."""
        why = options.row('--l-groups')['why']
        self.assertNotIn('Longer paths make it more often', why)
        self.assertRegex(why, r'`Move time` 2\.5 s or more finds it about as often as no limit\. When the PC finds none, try 2\.5 s\. 2 s finds it less often, 1\.5 s much less often$')
        self.assertNotIn('Shorter path', why)   # (work order 168 took that row out of the panel)
        self.assertTrue({'1500', '2000', '2500'} <= set(values(WAVE['--move-time-ms'])))

    def test_keep_and_steps(self):
        """L4: the key says `keep 1+`, and so does the line; a path of N has N steps (and N + 1 cells)."""
        for choice in WAVE['--shield-rule']['choices']:
            self.assertEqual(choice['short'], f'shield: {choice["label"]}')
        self.assertEqual(options.row('--max-moves')['does'], 'The path has N steps at most.')
        self.assertIn('a path of 32 steps at most', options.row('--move-time-ms')['why'])

    def test_the_pairs_that_cannot_go_together(self):
        for flags, option, words in (({'--l-groups': '3', '--first-wave-no': 'f'}, '--l-groups', 'L shapes go alone: clear the other rules first.'),
                                     ({'--l-groups': '1', '--2-match': 'w,first'}, '--l-groups', 'L shapes go alone: clear the other rules first.'),
                                     ({'--first-combos': 'max', '--total-combos': '6+'}, '--first-combos', "'Try most' goes without a rule for 'Combos, whole move'."),
                                     ({'--l-groups': '3', '--prefer': 'f'}, '--l-groups', 'L shapes go alone: clear the other rules first.'),
                                     ({'--l-groups': '3', '--keep': 'f'}, '--l-groups', 'L shapes go alone: clear the other rules first.'),
                                     ({'--clear-all': 'w,d', '--first-wave-no': 'd'}, '--clear-all', "One colour cannot be in 'Clear a colour' and in 'Never clear'."),   # work order 170: an option that is a key of a row now counts as the row
                                     ({'--clear-all': 'w,d,most', '--keep': 'l,d,first'}, '--clear-all', "One colour cannot be in 'Clear a colour' and in 'Never clear'."),
                                     ({'--prefer': 'dark', '--keep': 'd'}, '--clear-all', "One colour cannot be in 'Clear a colour' and in 'Never clear'."),
                                     ({'--first-wave-have': 'w,d', '--first-wave-no': 'dark'}, '--first-wave-have', "One colour cannot be 'must clear' and 'never' in the first batch.")):
            broken = options.apart(flags)
            self.assertEqual((broken.option, phone_texts.own('rules_refused', f'{broken.text}. Nothing changed')), (option, words))
        for flags in ({}, {'--l-groups': '3', '--overlay': 'grid', '--move-time-ms': '2500'}, {'--first-combos': '5+', '--total-combos': '8+'}, {'--clear-all': 'w', '--first-wave-no': 'd'}, {'--clear-all': 'w,most', '--keep': 'd,first'}, {'--prefer': 'w', '--clear-all': 'w', '--first-wave-no': 'd', '--keep': 'd'}):
            self.assertIsNone(options.apart(flags))


class Line(unittest.TestCase):
    def test_the_words_of_the_design(self):
        self.assertEqual(options.line({}), 'plain')
        self.assertEqual(options.line({'--shield-rule': 'keep_one', '--keep': 'f'}), 'keep: \u706b \u00b7 shield: keep 1+')   # the order of the list, not of the request
        self.assertEqual(options.line({'--shield-rule': 'keep_one', '--keep': 'f,first'}), 'never 1st: \u706b \u00b7 shield: keep 1+')
        self.assertEqual(options.line({'--shield-rule': 'keep_one', '--first-wave-no': 'f'}), 'never 1st: \u706b \u00b7 shield: keep 1+')   # work order 170: a call of before has the same words
        self.assertEqual(options.line({'--keep': 'w,f,g,l,d,h'}), 'keep: all 6')
        self.assertEqual(options.line({'--keep': 'f', '--first-wave-no': 'd', '--beam': '800'}), 'keep: \u706b \u00b7 never 1st: \u6697 \u00b7 other: 1')
        self.assertEqual(options.line({'--first-combos': '5+', '--first-wave-have': 'w,f,g,l,d'}), 'first 5+ \u00b7 must: 5 colours')
        self.assertEqual(options.line({'--first-combos': '6', '--total-combos': 'max', '--move-time-ms': '2000'}), 'first =6 \u00b7 total most \u00b7 time 2 s')
        self.assertEqual(options.line({'--clear-all': 'g,d'}), 'every: \u6728\u6697')
        self.assertEqual(options.line({'--first-wave-have': 'w,f,g,l,d,h'}), 'must: all 6')
        self.assertEqual(options.line({'--keep': 'w,f,g,d'}), 'keep: \u6c34\u706b\u6728\u6697')
        self.assertEqual(options.line({'--first-attr-combos': '5+', '--keep': 'f'}), 'first 5+ non-Heart \u00b7 keep: \u706b')   # work order 158: the new rows
        self.assertEqual(options.line({'--first-attr-combos': '6', '--move-time-ms': '1500'}), 'first =6 non-Heart \u00b7 time 1.5 s')
        self.assertEqual(options.line({'--l-groups': '3', '--move-time-ms': '4000'}), 'L x3 \u00b7 time 4 s')
        self.assertEqual(options.line({'--first-combos': 'max', '--move-time-ms': '4000'}), 'first try most \u00b7 time 4 s')
        self.assertEqual(options.line({'--shape-groups': '+,1,h', '--move-time-ms': '2500'}), '+ x1 \u5fc3 \u00b7 time 2.5 s')   # work order 177 (each value: test_shape_row.py)

    def test_each_colour_has_one_sign(self):
        """Work order 169, the owner: the words did not fit on a key. The sign is only the text of a key and of the line: the value that goes to the solver is the letter, as before."""
        self.assertEqual(options.COLOURS, (('w', '\u6c34'), ('f', '\u706b'), ('g', '\u6728'), ('l', '\u5149'), ('d', '\u6697'), ('h', '\u5fc3')))
        for row in (r for r in WAVE.values() if r['kind'] == 'set'):
            with self.subTest(row['id']):
                self.assertEqual(tuple((c['value'], c['label']) for c in row['choices'] if c['value'] not in row.get('batch', ())), options.COLOURS)
        self.assertEqual(options.line({'--first-wave-have': 'x'}), 'must: x')   # a text of another call that names no colour stays as it is

    def test_the_colours_that_clear_in_twos(self):
        """Work order 168: the colours of the order in the order of the list, as signs since work order 169; the longest texts of the row fit."""
        self.assertEqual(options.line({'--2-match': 'w,h'}), '2\u6d88: \u6c34\u5fc3')
        self.assertEqual(options.line({'--total-combos': '10+', '--2-match': 'h'}), 'total 10+ \u00b7 2\u6d88: \u5fc3')
        self.assertEqual(options.line({'--2-match': 'w,f,g,l,d,h'}), '2\u6d88: all 6')
        self.assertEqual(options.line({'--2-match': 'w,f,g,l,d,h', '--first-combos': '10+'}), 'first 10+ \u00b7 2\u6d88: all 6')   # the owner's rules of 2026-12-26
        self.assertEqual(options.line({'--2-match': 'w,f,g,d'}), '2\u6d88: \u6c34\u706b\u6728\u6697')
        self.assertEqual(options.line({'--2-match': 'heart'}), '2\u6d88: \u5fc3')   # the word of another call
        self.assertEqual(options.line({'--2-match': 'w,h,first', '--total-combos': '10+'}), 'total 10+ \u00b7 2\u6d88 1st: \u6c34\u5fc3')
        self.assertEqual(options.line({'--2-match': 'h,later'}), '2\u6d88 later: \u5fc3')
        self.assertEqual(options.line({'--2-match': 'w,f,g,l,d,h,first'}), '2\u6d88 1st: all 6')

    def test_more_rules_than_fit(self):
        flags = {'--first-combos': '5+', '--total-combos': '8+', '--first-wave-have': 'w,f', '--keep': 'g', '--clear-all': 'd', '--shield-rule': 'clear_none', '--move-time-ms': '1000'}
        self.assertEqual(options.line(flags), 'first 5+ \u00b7 shield: clear none \u00b7 +5')
        self.assertEqual(options.line({k: v for k, v in flags.items() if k != '--shield-rule'}), 'first 5+ \u00b7 total 8+ \u00b7 must: \u6c34\u706b \u00b7 +3')
        self.assertEqual(options.line({'--first-wave-have': 'w,l,h', '--keep': 'f,g,d'}), 'must: \u6c34\u5149\u5fc3 \u00b7 keep: \u706b\u6728\u6697')   # (with the words of before: `+1`)

    def test_a_sign_counts_as_two(self):
        """Review 169, L1: three rows of colours in 40 characters were wider than the two lines of the bar, and the end of the status was not visible."""
        flags = {'--first-wave-have': 'w,f,l,d,h', '--clear-all': 'f,g,l,d,h', '--2-match': 'w,f,g,d,h'}
        self.assertEqual(options.line(flags), 'must: \u6c34\u706b\u5149\u6697\u5fc3 \u00b7 +2')
        self.assertEqual(options.line(dict(flags, **{'--clear-all': 'f,g,l'})), 'must: \u6c34\u706b\u5149\u6697\u5fc3 \u00b7 every: \u706b\u6728\u5149 \u00b7 +1')

    def test_the_shield_rule_is_always_named(self):
        """Review 153, point 11: `first 8+ . never: 5 colours . +2` hid the shield rule. A wrong shield rule hurts the most (the design, section 5.2): the line names it at each plan."""
        self.assertEqual(options.line({'--first-combos': '8+', '--keep': 'w,f,g,l,d,first', '--shield-rule': 'keep_one', '--move-time-ms': '1500'}), 'first 8+ \u00b7 shield: keep 1+ \u00b7 +2')
        self.assertEqual(options.line({'--first-wave-have': 'w,f,g,d', '--keep': 'l,h', '--clear-all': 'w,f,g,d', '--shield-rule': 'clear_none'}), 'must: \u6c34\u706b\u6728\u6697 \u00b7 shield: clear none \u00b7 +2')
        shields, rest = [c['value'] for c in WAVE['--shield-rule']['choices']], [r for r in WAVE.values() if r['id'] != '--shield-rule']
        for shield in shields:   # each shield rule, with the longest text of each other row
            flags = {'--shield-rule': shield}
            for row in rest:
                flags[row['id']] = max(values(row), key=lambda value: len(options.line({row['id']: value})))   # noqa: B023
                text = options.line(flags)
                self.assertIn(options.line({'--shield-rule': shield}), text.split(' \u00b7 '), text)
                self.assertLessEqual(room(text), options.LINE, text)
        self.assertEqual(options.line({'--shield-rule': 'keep:1', '--first-wave-have': 'w,f,g,l,d', '--keep': 'h', '--clear-all': 'w,f,g,d'}), 'must: 5 colours \u00b7 shield: keep:1 \u00b7 +2')   # also a value of another call
        self.assertEqual(options.line({'--shield-rule': 'keep:1', '--first-wave-have': 'w,f,g,d', '--keep': 'l,h'}), 'must: \u6c34\u706b\u6728\u6697 \u00b7 shield: keep:1 \u00b7 +1')   # 39 characters for the three rules, but a sign counts as two
        self.assertEqual(options.line({'--first-attr-combos': '6', '--shield-rule': 'clear_none', '--clear-all': 'd', '--move-time-ms': '1500'}), 'shield: clear none \u00b7 +3')   # no other rule has room (review 169, L3)

    def test_at_most_40_characters(self):
        """The longest text of each row alone, of each two rows, and of all rows."""
        longest = {}
        for row in WAVE.values():
            colours = [c['value'] for c in row['choices'] if c['value'] not in row.get('batch', ())]
            sets = [row['join'].join((*c, *when)) for n in range(1, 7) for c in itertools.combinations(colours, n) for when in ((), *((b,) for b in row.get('batch', ())))] if row['kind'] == 'set' else values(row)
            longest[row['id']] = max(sets, key=lambda value: room(options.line({row['id']: value})))
            self.assertLessEqual(room(options.line({row['id']: longest[row['id']]})), 30, row['id'])
        for n in (2, 3, 4, len(longest)):
            for names in itertools.combinations(longest, n):
                text = options.line({name: longest[name] for name in names})
                self.assertLessEqual(room(text), options.LINE, text)
                self.assertRegex(text, r'^[a-zL2]')
        self.assertLessEqual(len(options.line({name: 'x' * 80 for name in rules.FLAGS})), options.LINE)

    def test_a_rule_that_the_list_does_not_offer_is_never_left_out(self):
        """Another client can set a flag with the calls of before. The line counts it, and such a wave is never `plain`."""
        self.assertEqual(options.line({'--stop-rows': '0'}), 'other: 1')
        self.assertEqual(options.line({'--first-wave-no': 'fire', '--beam': '800', '--start': '0,0'}), 'never 1st: \u706b \u00b7 other: 2')
        self.assertEqual(options.line({'--first-combos': '3+', '--shield-rule': 'keep:1'}), 'first 3+ \u00b7 shield: keep:1')   # a value of another call that is no choice
        self.assertEqual(options.line({'--max-moves': '32'}), 'path 32')   # (it had a row until work order 168; issue #151: an older call can still set it, and the line says what it is)
        self.assertEqual(options.line({'--max-moves': '32', '--move-time-ms': '1500', '--beam': '800'}), 'time 1.5 s \u00b7 path 32 \u00b7 other: 1')
        self.assertEqual(options.line({'--move-time-ms': '5000', '--first-attr-combos': '8+'}), 'non-Heart 8+ \u00b7 time 5000')
        self.assertEqual((options.line({'--combo-policy': 'auto'}), options.line({'--combo-policy': 'off'})), ('plain', 'other: 1'))   # the default that the service adds by itself is no rule

    def test_which_rules_are_about_the_enemy(self):
        self.assertFalse(options.enemy({}))
        self.assertFalse(options.enemy({'--max-moves': '32'}))
        self.assertFalse(options.enemy({'--max-moves': '32', '--move-time-ms': '1500'}))
        for name in rules.FLAGS:
            if name not in ('--2-match', '--2-match-when', '--convert', '--max-moves', '--move-time-ms', '--prefer'):   # (--convert, work order 173: runes that turn are the work of a card of the team)
                self.assertTrue(options.enemy({name: 'x', '--max-moves': '32'}), name)   # every flag that the list does not offer counts as a rule about the enemy
        self.assertFalse(options.enemy({'--combo-policy': 'auto', '--max-moves': '32'}))   # but not the default of spin.sh
        for value in values(WAVE['--2-match']):   # work order 168: a word about the TEAM: a new enemy does not make it wrong
            self.assertFalse(options.enemy({'--2-match': value, '--move-time-ms': '1500', '--total-combos': 'max'}))
            self.assertTrue(options.enemy({'--2-match': value, '--total-combos': '10+'}))   # the number for the enemy beside it is to check
        for wish in ({'--clear-all': 'w,f,most'}, {'--prefer': 'w,f'}):   # work order 170: a wish is no demand that another enemy could break. The strict rule of the same row is one, and so is a kept colour
            self.assertFalse(options.enemy({**wish, '--move-time-ms': '1500', '--total-combos': 'max'}))
            self.assertTrue(options.enemy({**wish, '--keep': 'd'}))
        self.assertTrue(options.enemy({'--clear-all': 'w,f'}))
        self.assertTrue(options.enemy({'--keep': 'w,first'}))

    def test_as_many_combos_as_possible_is_no_word_about_an_enemy(self):
        """The owner's battle of 2026-12-26: with `total most` alone Auto refused four plans (`rules_check`) for rules that no new enemy can break. `max` of the two rows of combos counts as the plain
        wave does. The subset proof: with any other rule beside it the answer is the one of before, and no other value of these rows changed. Work order 170: `most` of the row `Clear a colour` is the third one."""
        self.assertEqual({(r['id'], r['no_word']) for r in options.TABLE if 'no_word' in r}, {('--first-combos', ('max',)), ('--total-combos', ('max',)), ('--clear-all', ('most',)), ('--prefer', True)})
        most = {('--first-combos', 'max'), ('--total-combos', 'max'), ('--prefer', 'x')} | {('--clear-all', value) for value in values(WAVE['--clear-all']) if value.endswith(',most')}
        before = lambda flags: any((options.row(name) or {}).get('group') not in ('path', 'team') for name in options._said(flags))   # noqa: E731  (work order 154: every value of a row of the group `enemy`)
        every = [(name, value) for name, r in WAVE.items() for value in values(r)] + [(name, 'x') for name in rules.FLAGS if name not in WAVE] + [('--combo-policy', 'auto')]
        changed = set()
        for n in (1, 2):
            for some in itertools.combinations(every, n):
                if len({name for name, _ in some}) == n:
                    flags = dict(some)
                    if options.enemy(flags) != before(flags):
                        self.assertFalse(options.enemy(flags), flags)
                        changed.add(frozenset(some))
        path = [(name, value) for name, r in WAVE.items() if r['group'] != 'enemy' for value in values(r)] + [('--max-moves', 'x'), ('--2-match-when', 'x'), ('--convert', 'x'), ('--combo-policy', 'auto')]
        self.assertEqual(changed, {frozenset(some) for m in most for some in ((m,), *((m, p) for p in (*path, *most) if p[0] != m[0]))})   # `max` or `most` alone, beside a rule about the path, and beside each other
        for m in (('--first-combos', 'max'), ('--total-combos', 'max')):   # three rules, of the owner's battle: his `Clear ALL Dark` beside it is a word about ONE enemy
            self.assertTrue(options.enemy(dict([m, ('--clear-all', 'd'), ('--max-moves', '32')])))


class PathRows(unittest.TestCase):
    """Work order 158: the rules of the group `path` (the row `Move time`, and `--max-moves` of a call of before). They are never to check after a doubt about the enemy, because they can only make the path shorter."""
    FAST_HOLD = touch_profile.named(seam.PROFILE)   # the touch of the service

    def cap(self, *typed, **more):
        """The one option about the length that the solver gets (spin_one.route_flags)."""
        said, = spin_one.route_flags(list(typed), self.FAST_HOLD, **more)
        return int(said.removeprefix('--max-moves='))

    def test_each_choice_makes_the_path_shorter_and_never_longer(self):
        plain = self.cap()
        self.assertEqual(plain, 120)   # the words of the page
        for name in ('--move-time-ms',):
            caps = [self.cap(f'{name}={c["value"]}') for c in WAVE[name]['choices']]
            self.assertEqual(caps, sorted(set(caps)), name)   # each key does something else, in the order of the keys
            self.assertLess(caps[-1], plain, name)
        self.assertEqual(options.MOVE_TIMES[-1], 4500)
        self.assertLess(options.MOVE_TIMES[-1], route_limit.DEFAULT_MOVE_TIME_MS)   # 5000 ms and more opens a path that the game cuts in the middle: never a choice
        self.assertGreaterEqual(options.MOVE_TIMES[0], 1000)   # route_limit refuses less
        for c in (8, 32, 64):   # `--max-moves` of a call of before (no row since work order 168)
            for d in WAVE['--move-time-ms']['choices']:
                self.assertEqual(self.cap(f'--max-moves={c}', f'--move-time-ms={d["value"]}'), min(self.cap(f'--max-moves={c}'), self.cap(f'--move-time-ms={d["value"]}')))

    def test_the_move_time_of_the_recorded_commands_is_a_path_of_32_cells(self):
        """245 of the 715 recorded commands have --move-time-ms=1500, and work order 154 found that 76 of the 130 without a team get another path without it. The solver never sees the option: it
        gets the same --max-moves=32 from both options, so it finds the same path."""
        self.assertEqual(spin_one.route_flags(['--clear-all=w', '--move-time-ms=1500'], self.FAST_HOLD), ['--clear-all=w', '--max-moves=32'])
        self.assertEqual(spin_one.route_flags(['--clear-all=w', '--max-moves=32'], self.FAST_HOLD), ['--clear-all=w', '--max-moves=32'])

    def test_a_move_time_of_the_panel_never_gives_a_team_a_longer_path(self):
        """A typed --move-time-ms wins over the one of a team profile (spin_one.apply_team). No team of the list has one today. When a profile gets one, this row can make its path longer: then it is
        no rule of the group `path` any more."""
        import team_profile
        for name in options.teams():
            profile = team_profile.for_tools(name, False)
            own = self.cap(*([f'--move-time-ms={team_profile.move_time_ms(profile)}'] if team_profile.move_time_ms(profile) else []), cap=team_profile.route_limit(profile))
            for ms in options.MOVE_TIMES:
                typed, _, limit, _ = spin_one.apply_team([f'--team={name}', f'--move-time-ms={ms}'])
                self.assertLessEqual(self.cap(*(o for o in typed if o.startswith('--move-time-ms=')), cap=limit), own, name)


class Page(unittest.TestCase):
    """Work order 158: OPTIONS-TABLE.md, the page for the owner."""
    KEPT = json.loads(options.TYPED.read_text(encoding='utf-8'))

    def test_the_page_is_up_to_date(self):
        self.assertEqual(options.PAGE.read_text(encoding='utf-8'), options.page(), 'run `python bridge/options.py --page`')

    def test_the_page_has_each_option_one_time(self):
        rows = [line.split(' | ') for line in options.PAGE.read_text(encoding='utf-8').splitlines() if line.startswith('| `')]
        self.assertEqual(sorted(re.match(r'\| `([^`]+)`', cells[0])[1] for cells in rows), sorted(r['id'] for r in options.TABLE))
        self.assertEqual({len(cells) for cells in rows}, {5})
        shown = [r['id'] for r in options.wave_rows(**SAYS_LONG)]
        for cells in rows:
            r = options.row(re.match(r'\| `([^`]+)`', cells[0])[1])
            self.assertEqual(cells[1], r['does'])
            self.assertEqual(cells[2], f'**yes**: {r["title"]}' if r['id'] in shown else 'no', r['id'])
            self.assertTrue(cells[3].startswith(r['why'] + '.'), cells)
            self.assertEqual(cells[3].endswith(options.COMES.get(r.get('comes'), '-')[1:] + '**'), r['id'] not in shown, cells)   # each `no` says what brings it
            self.assertRegex(cells[4], r'^(\d+|-) \|$')

    def test_the_counts_of_the_page(self):
        """From the kept options of the recorded commands (golden/typed-options.json): 715 commands, each option counted one time for a command."""
        self.assertEqual(sum(n for n, _ in self.KEPT['sets']), 715)
        self.assertEqual(len({tuple(typed) for _, typed in self.KEPT['sets']}), len(self.KEPT['sets']))
        found = options.used(self.KEPT['sets'])
        self.assertEqual({name: found[name] for name in ('--first-combos', '--first-attr-combos', '--move-time-ms', '--use-team-ignores', '--defender', '--first-runes')},
                         {'--first-combos': 238, '--first-attr-combos': 40, '--move-time-ms': 249, '--use-team-ignores': 98, '--defender': 70, '--first-runes': 0})   # the numbers of the design and of work order 154
        self.assertEqual({name for name in found if options.row(name) is None}, set())   # no typed option without a row
        with patch.object(options, 'teams', lambda: ['1-28']):
            made = options.counts(self.KEPT['sets'])
        self.assertEqual(made, dict(all=715, typed=521, read=551, search=597))   # (17 fewer than before work order 168: 15 commands with --max-moves=32 and 2 with --first-combos=3+; 4 more with the row for enhanced runes, work order 179)
        text = options.PAGE.read_text(encoding='utf-8')
        self.assertIn('The app can make 521 of them as they were typed. It can make 551 when the PC reads the arena', text)
        self.assertIn(f'in 15 lines of keys. The panel scrolls and has room for {LONG[0]["MOST_LINES"]} lines.', text)

    def test_nothing_private_in_the_kept_options(self):
        """The file is in a public repository: the options only, no folder, no name of a move, no path."""
        self.assertEqual(set(self.KEPT), {'about', 'counted', 'sets'})
        for n, typed in self.KEPT['sets']:
            self.assertGreater(n, 0)
            for option in typed:
                self.assertRegex(option, r'^--[a-z0-9-]+(=[^=/\\\s]{1,150})?$')


class Texts(unittest.TestCase):
    def test_the_refusals_have_their_texts(self):
        self.assertEqual({code: phone_texts.LATER[code] for code in ('rules_refused', 'options_changed', 'rules_check')},
                         dict(rules_refused='The PC does not take this rule. The rules did not change.', options_changed='The list of rules on the PC is new. Tap Rules again.',
                              rules_check='The enemy may have changed. Check the rules of this wave, then tap Auto.'))
        self.assertIn('rules_changed', phone_texts.STOPS)
        self.assertNotIn('rules_refused', core.PHONE)   # the copy of the app does not grow
        for row in options.TABLE:
            if row['cls'] == 'A':
                self.assertLessEqual(len(f'The PC does not take this rule: {row["title"]}. The rules did not change.'), 90, row['title'])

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
            for option in ('--first-combos=5+', '--first-combos=6', '--first-combos=max', '--first-combos=9+', '--first-combos=10+', '--first-attr-combos=6', '--total-combos=max', '--first-wave-have=d,l', '--clear-all=wood', '--shield-rule=clear_none',
                           '--2-match=h', '--2-match=heart,water', '--2-match-when=first', '--first-wave-no=f', '--first-wave-no=dark,light', '--keep=f', '--prefer=f,w', '--move-time-ms=1500', '--move-time-ms=5000', '--team=1-28', '--dry', '--no-final', '--combo-policy=auto'):
                self.assertTrue(options.covered(option), option)
            for option in ('--first-combos=3+', '--first-combos=11+', '--max-moves=32', '--2-match=x', '--2-match-when=x', '--first-wave-no=x', '--keep=x', '--move-time-ms=1600', '--move-time-ms=6000', '--team=1-29', '--combo-policy=off', '--use-team-ignores', '--defender=unlisted', '--arena', '--beam=800',
                           '--first-runes=2', '--start=0,0', '--clear-all=', '--sticky'):
                self.assertFalse(options.covered(option), option)

    def test_the_set_of_the_panel_for_a_typed_command(self):
        with patch.object(options, 'teams', lambda: ['1-28']):
            self.assertEqual(options.panel(['--team=1-28', '--clear-all=fire,water', '--move-time-ms=1500', '--dry', '--combo-policy=auto']), (dict(team='1-28'), {'--clear-all': 'w,f', '--move-time-ms': '1500'}))
            self.assertEqual(options.panel(['--dry', '--move-time-ms=5000']), ({}, {}))   # what the tools do without it: the plain wave
            self.assertEqual(options.panel(['--2-match=h,w', '--2-match-when=later', '--dry']), ({}, {'--2-match': 'w,h,later'}))   # work order 168
            self.assertEqual(options.panel(['--first-wave-no=light,fire', '--dry']), ({}, {'--first-wave-no': 'f,l'}))   # work order 177: the row `Not in 1st batch` (before: the key `1st only` of `Never clear`)
            self.assertEqual(options.check(rules.form(options.panel(['--first-wave-no=light,fire', '--dry'])[1])), {'--keep': 'f,l,first'})   # as `--by-rules` sends it: its session says no word
            self.assertEqual(options.panel(['--keep=l,f']), ({}, {'--keep': 'f,l'}))
            self.assertEqual(options.panel(['--prefer=f,w']), ({}, {'--clear-all': 'w,f,most'}))
            self.assertIsNone(options.panel(['--first-combos=5+', '--start=0,0']))
            self.assertEqual(options.panel(['--first-combos=5+', '--start=0,0', '--arena'], options.READ), ({}, {'--first-combos': '5+'}))
            self.assertIsNone(options.panel(['--first-combos=5+', '--use-team-ignores', '--team=1-28'], options.READ))
            self.assertIsNone(options.panel(['--first-combos=max', '--total-combos=6+']))   # each option is a choice, and the service refuses the set
            self.assertIsNone(options.panel(['--first-wave-have=w', '--first-wave-no=w']))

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
            self.assertIn('as they were typed: 3\n', text)
            self.assertIn('on the picture by itself): 4\n', text)
            self.assertIn('what the other 0 commands have', text)
            with patch.object(options, 'TYPED', root / 'typed.json'):   # the file for the counts of the page: no folder and no name of a move in it
                options.keep_typed([*found, ('x', 'y', ['--dry', '--first-combos=5+'])], '2026-12-26')
                kept = json.loads((root / 'typed.json').read_text(encoding='utf-8'))
            self.assertEqual((kept['counted'], kept['sets'][0]), ('2026-12-26', [2, ['--dry', '--first-combos=5+']]))
            self.assertEqual(sorted(tuple(typed) for _, typed in kept['sets']), [(), ('--arena', '--first-attr-combos=5+'), ('--clear-all=g', '--move-time-ms=1500'), ('--dry', '--first-combos=5+')])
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

    def test_the_table_of_the_two_ways(self):
        flags = {'--first-attr-combos': '5+'}
        plan, other = dict(code='plan', path=['0,0'], got={'--max-moves': '120'}), dict(code='plan', path=['1,0'], got={'--max-moves': '120'})
        self.assertEqual([options._verdict(*two) for two in ((plan, plan), (plan, other), (plan, dict(code='no_plan')), (dict(code='no_plan'), dict(code='no_plan')))], ['same path', 'other path', 'other answer', 'same refusal'])
        text = options.by_rules_table([dict(flags=flags, verdict='same path', solver=True), dict(flags=flags, verdict='same refusal', solver=True), dict(flags={'--move-time-ms': '1500'}, verdict='other path', solver=False)])
        self.assertIn('3 recorded commands that the panel can make, on their planning frames: same path 1, same refusal 1, other path 1; the solver got the same options: 2', text)
        self.assertIn('     2  --first-attr-combos: same path 1, same refusal 1', text)


if __name__ == '__main__':
    unittest.main()
