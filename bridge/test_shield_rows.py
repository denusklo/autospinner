"""Work order 179 (issue #183): the five rows of the shields that count runes, groups or combos, below the rows of before in the list of an app whose panel scrolls (PROTOCOL.md, "The long list"):
`Runes, 1st batch`, `Enhanced runes, 1st batch`, `Many runes of one colour`, `Equal groups, 1st batch`, `Combos, at most`.
The rows as the service gives them, and the three lists of before; what a value can be, what goes together; the words of the status line; and over HTTP, with the frames of test_bridge.py (made up: no recording, no
device): the plans, Auto (each one waits for Go), the green grid, what is no path, the line of the log after a move. The searches: phone/test-shield-demands.js. The second count: test_wo179_shields.py of the tour skill."""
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
import first_live  # noqa: E402
import options  # noqa: E402
import phone_texts  # noqa: E402
import rules  # noqa: E402
import seam  # noqa: E402
import shape_groups  # noqa: E402
import turn  # noqa: E402

RUNES, BRIGHT, TYPE, EQUAL, MOST = ROWS = ('--first-runes', '--first-wave-have-enhanced', '--type-runes', '--equal-groups', '--most-combos')
TURNED, KNOWS = dict(twos_stay=True, turned_runes=True), dict(twos_stay=True, turned_runes=True, long_list=True)
LIST = 'options?twos_stay&turned_runes&long_list'
KIND = {RUNES: 'rune_count', BRIGHT: 'enhanced_runes', TYPE: 'type_runes', EQUAL: 'equal_groups', MOST: 'most_combos'}


def batches(board, path):
    """[[(letter, cells)]] of each batch: the BOARD (five texts) after the finger went along PATH, by an own count."""
    cells = {(x, y): c for y, row in enumerate(board) for x, c in enumerate(row)}
    route = [tuple(map(int, c.split(','))) for c in path]
    for a, b in itertools.pairwise(route):
        assert abs(a[0] - b[0]) + abs(a[1] - b[1]) == 1
        cells[a], cells[b] = cells[b], cells[a]
    out = []
    while True:
        gone = {c for x, y in cells for line in ([(x, y), (x + 1, y), (x + 2, y)], [(x, y), (x, y + 1), (x, y + 2)]) if len({cells.get(c, c) for c in line}) == 1 for c in line}
        if not gone:
            return out
        left, groups = set(gone), []
        while left:
            todo, group = [left.pop()], []
            while todo:
                x, y = todo.pop()
                group.append((x, y))
                near = {c for c in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)) if c in left and cells[c] == cells[x, y]}
                left -= near
                todo += near
            groups.append((cells[group[0]], group))
        out.append(groups)
        for x in range(6):
            stay = [cells[x, y] for y in range(4, -1, -1) if (x, y) in cells and (x, y) not in gone]
            for y in range(5):
                cells.pop((x, y), None)
            cells.update({(x, 4 - n): c for n, c in enumerate(stay)})


def rested(plan, most=99):
    """The board (five texts) that the path of PLAN leaves, with a new rune in each empty cell that makes no line. MOST: so many batches clear (the green grid: 1)."""
    cells = {(x, y): c for y, row in enumerate(plan['board']) for x, c in enumerate(row)}
    route = [tuple(map(int, c.split(','))) for c in plan['path']]
    for a, b in itertools.pairwise(route):
        cells[a], cells[b] = cells[b], cells[a]
    for batch in batches(plan['board'], plan['path'])[:most]:
        gone = {cell for _, some in batch for cell in some}
        for x in range(6):
            stay = [cells[x, y] for y in range(4, -1, -1) if (x, y) in cells and (x, y) not in gone]
            for y in range(5):
                cells.pop((x, y), None)
            cells.update({(x, 4 - n): c for n, c in enumerate(stay)})
    for x, y in itertools.product(range(6), range(5)):
        if (x, y) not in cells:
            near = [{cells.get((x + i * dx, y + i * dy)) for i in some} for dx, dy in ((1, 0), (0, 1)) for some in ((-2, -1), (-1, 1), (1, 2))]
            cells[x, y] = next(c for c in 'wfgldh' if {c} not in near)
    return [''.join(cells[x, y] for x in range(6)) for y in range(5)]


def drawn(rows):
    """The picture of the board ROWS (five texts), made of the runes of the board of the frames."""
    out = base.PLAIN.copy()
    for (x, y), c in {(x, y): c for y, row in enumerate(rows) for x, c in enumerate(row)}.items():
        i, j = turn.PLAIN.index(c) % 6, turn.PLAIN.index(c) // 6
        out[90 * y:90 * y + 90, 90 * x:90 * x + 90] = base.PLAIN[90 * j:90 * j + 90, 90 * i:90 * i + 90]
    return out


def refusal(flags, **knows):
    try:
        options.check(flags, **knows)
    except options.NotTaken as error:
        return error.option, phone_texts.own('rules_refused', f'{error.text}. Nothing changed')
    return None


class Lists(unittest.TestCase):
    def test_the_five_rows_as_the_app_gets_them(self):
        new = options.listing('full', ['1-28'], **KNOWS)['wave'][-5:]
        colours = [{'value': v, 'label': sign} for v, sign in options.COLOURS]
        self.assertEqual(json.loads(json.dumps(new)), [
            {'id': RUNES, 'title': 'Runes, 1st batch', 'group': 'enemy', 'kind': 'number', 'before': '', 'least': 3, 'most': 30, 'begin': 13, 'join': ',', 'short': 'first', 'choices': [{'value': 'more', 'label': 'or more'}]},
            {'id': BRIGHT, 'title': 'Enhanced runes, 1st batch', 'group': 'enemy', 'kind': 'set', 'join': ',', 'short': 'enhanced', 'choices': colours},
            {'id': TYPE, 'title': 'Many runes of one colour', 'group': 'enemy', 'kind': 'picks', 'join': ',', 'picks': [{'id': 'type'}, {'id': 'number', 'begin': '6'}],
             'choices': [*({**c, 'pick': 'type'} for c in colours), *({'value': n, 'label': n, 'pick': 'number', 'part': part} for part, some in (('at least', '5 6 9 10 12'), ('or', '15 20 25 30')) for n in some.split())]},
            {'id': EQUAL, 'title': 'Equal groups, 1st batch', 'group': 'enemy', 'kind': 'set', 'join': ',', 'short': 'equal', 'choices': colours},
            {'id': MOST, 'title': 'Combos, at most', 'group': 'enemy', 'kind': 'number', 'before': '', 'least': 1, 'most': 20, 'begin': 4, 'join': ',', 'short': 'combos', 'choices': []}])

    def test_each_other_list_stays_as_it_is(self):   # the hash of the whole text: a change of one letter is a change for an app that is out there (test_shape_row.py has the same ones)
        for knows, whole in (({}, 'b2ed2dfa16ffb999'), (dict(twos_stay=True), '557fdbe70485ac60'), (TURNED, '92b71fef16ee2051')):
            found = options.listing('full', ['1-28'], **knows)
            self.assertEqual(sha256(json.dumps(found, ensure_ascii=False).encode()).hexdigest()[:16], whole)
            self.assertFalse(set(ROWS) & {r['id'] for r in found['wave']} or set(ROWS) & {name for pair in found['not_together'] for name in pair['ids']})
            for name, value in ((RUNES, '13'), (BRIGHT, 'w'), (TYPE, 'w,6'), (EQUAL, 'w,f'), (MOST, '4')):
                self.assertEqual(refusal({name: value}, **knows)[0], name)   # an app without the row cannot choose it
                self.assertIsNone(options.title(name, knows))


class Sets(unittest.TestCase):
    def test_the_values_and_their_words(self):
        for flags, solver, line in (
                ({RUNES: '13'}, {RUNES: '13'}, 'first =13 runes'), ({RUNES: '30,more'}, {RUNES: '30+'}, 'first 30+ runes'), ({BRIGHT: 'l,d'}, {BRIGHT: 'l,d'}, 'enhanced: \u5149\u6697'),
                ({BRIGHT: 'w,f,g,l,d'}, {BRIGHT: 'w,f,g,l,d'}, 'enhanced: 5 colours'), ({TYPE: 'w,6'}, {TYPE: 'w,6'}, '\u6c34 >= 6'), ({TYPE: 'h,20'}, {TYPE: 'h,20'}, '\u5fc3 >= 20'), ({EQUAL: 'w,f'}, {EQUAL: 'w,f'}, '\u6c34=\u706b'),
                ({EQUAL: 'w,f,g,l,d'}, {EQUAL: 'w,f,g,l,d'}, '\u6c34=\u706b=\u6728=\u5149=\u6697'), ({MOST: '4'}, {MOST: '4'}, 'combos <= 4'), ({MOST: '20'}, {MOST: '20'}, 'combos <= 20'),
                ({TYPE: 'w,6', EQUAL: 'w,f', MOST: '4'}, {TYPE: 'w,6', EQUAL: 'w,f', MOST: '4'}, '\u6c34 >= 6 \u00b7 \u6c34=\u706b \u00b7 combos <= 4')):
            with self.subTest(line):
                self.assertEqual((options.check(flags, **KNOWS), rules.typed(flags), options.line(flags, **KNOWS), options.shown(flags, **KNOWS)), (flags, solver, line, flags))
                self.assertLessEqual(options._room(line), options.LINE)
                self.assertTrue(options.enemy(flags))   # a word about ONE enemy: another one puts it in doubt
                self.assertEqual(options.check({**flags, '--overlay': 'grid', '--move-time-ms': '2500'}, **KNOWS), {**flags, '--overlay': 'grid', '--move-time-ms': '2500'})

    def test_what_is_no_value(self):
        for name, bad in ((RUNES, ('', '2', '31', '13+', '013', 'more', '13,more,more', '13,x', 'max')), (BRIGHT, ('', 'x', 'd,l', 'w,w', 'light')), (TYPE, ('', 'w', '6', '6,w', 'w,7', 'w,6,f', 'w,f,6', 'a,6', 'w,06')),
                          (EQUAL, ('', 'f,w', 'w,x', 'w,f,f')), (MOST, ('', '0', '21', '4+', '4,more', 'max', '4,'))):
            for value in bad:
                with self.subTest(name, value=value):
                    self.assertEqual(refusal({name: value, '--overlay': 'grid'}, **KNOWS)[0], name)
        self.assertEqual(refusal({EQUAL: 'w'}, **KNOWS), (EQUAL, "Mark two colours or more for 'Equal groups'."))   # the list cannot say it, so the panel lets him mark one
        for name in ROWS:
            self.assertLessEqual(len(f'The PC does not take this rule: {options.title(name)}. The rules did not change.'), 90)

    def test_what_goes_together(self):
        """Each of the five beside each other row of the panel: refused is what the solver refuses too (test_options.py asks it), with words that name the rows."""
        mine = {RUNES: '13', BRIGHT: 'w,l', TYPE: 'w,6', EQUAL: 'w,f', MOST: '4'}
        other = {'--first-combos': '4+', '--first-attr-combos': '4+', '--total-combos': '5+', '--first-wave-have': 'w,g', '--keep': 'w', '--first-wave-no': 'w', '--clear-all': 'w', '--2-match': 'w', '--convert': 'start:5',
                 '--shield-rule': 'keep_one', '--shape-groups': 'T,1', '--overlay': 'grid', '--move-time-ms': '2500'}
        self.assertEqual({*mine, *other}, {r['id'] for r in options.wave_rows(**KNOWS)})
        no = {(RUNES, '--first-combos'), (RUNES, '--first-attr-combos'), (BRIGHT, '--convert'), (BRIGHT, '--keep'), (BRIGHT, '--first-wave-no'), (TYPE, '--keep'), (EQUAL, '--keep'), (EQUAL, '--first-wave-no'), (MOST, '--total-combos'),
              *((name, '--shape-groups') for name in mine)}   # (--total-combos=5+ beside 4 at most: the numbers)
        for (one, a), (two, b) in itertools.chain(itertools.combinations(mine.items(), 2), itertools.product(mine.items(), other.items())):
            with self.subTest(one, two=two):
                refused = refusal({one: a, two: b}, **KNOWS)
                self.assertEqual(refused is not None, (one, two) in no)
                if refused:
                    self.assertTrue(refused[1] and len(refused[1]) <= 90, refused)
        for flags, words in (({MOST: '4', '--first-combos': '5+'}, "At most 4 combos, and 'Combos, first batch' asks for more."), ({MOST: '1', '--total-combos': '5+'}, "At most 1 combo, and 'Combos, whole move' asks for more."),
                             ({MOST: '5', '--first-attr-combos': '6'}, "At most 5 combos, and 'Non-Heart combos, 1st batch' asks for more."), ({MOST: '9', '--first-combos': 'max'}, "'Try most' goes without 'Combos, at most'."),
                             ({MOST: '9', '--total-combos': 'max'}, "'Combos, whole move: most' goes without 'Combos, at most'."), ({TYPE: 'h,6', '--keep': 'w,h'}, "One colour cannot be in 'Many runes' and in 'Never clear'."),
                             ({EQUAL: 'w,f', '--first-wave-no': 'f'}, "One colour cannot be in 'Equal groups' and in 'Not in 1st batch'."), ({TYPE: 'w,6', '--shape-groups': 'L,1'}, 'A shape goes alone: clear the other rules first.')):
            self.assertEqual(refusal(flags, **KNOWS)[1], words)
        for flags in ({MOST: '5', '--first-combos': '5+'}, {MOST: '4', '--first-combos': '4'}, {TYPE: 'w,6', '--first-wave-no': 'w'}, {TYPE: 'w,6', '--keep': 'f'}, dict(list(mine.items())[1:])):   # (Water in a later batch only: the solver looks for it)
            self.assertIsNone(refusal(flags, **KNOWS), flags)
        with self.assertRaisesRegex(ValueError, 'cannot go with'):
            rules.check_flags({RUNES: '13,more', '--first-combos': '5+'})
        with self.assertRaisesRegex(ValueError, 'solved alone'):
            rules.check_flags({'--l-groups': '1', MOST: '4'})

    def test_the_number_of_runes_has_the_form_of_the_panel(self):
        """`13,more` in the panel, `13+` in the tools: the same for `rules_now.flags`, for what the service offers, and for a typed command."""
        self.assertEqual((options.shown({RUNES: '20+'}, **KNOWS), options.shown({RUNES: '20,more'}, **TURNED), options.shown({RUNES: '20'}, **KNOWS)), ({RUNES: '20,more'}, {RUNES: '20+'}, {RUNES: '20'}))
        self.assertEqual((rules.offer({RUNES: '20+'}, own=options.own_rows(**KNOWS)), rules.offer({RUNES: '20,more'})), ({RUNES: '20,more'}, {RUNES: '20+'}))
        self.assertEqual(options.line({RUNES: '20+'}, **TURNED), 'first 20+ runes')   # a call of before
        self.assertEqual([options.panel([f'{RUNES}={value}'])[1] for value in ('20+', '23')], [{RUNES: '20,more'}, {RUNES: '23'}])


class Http(base.Http):
    """The app whose panel scrolls. The search has a fixed number of states. The board of the frames has 7 Water and 9 Light runes, and fewer than five of each other type."""
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.service.bridge.speeds['full'] = (('--search-ms=0', '--search-states=300000'), None)

    def shot(self, percent=80, board=None):
        return base.raw(base.filled(percent), board)

    def log(self):
        return (self.session.folder / 'actions.log').read_text(encoding='utf-8')

    def use(self, flags):
        return self.app.post('session/rules', dict(options=self.app.get(LIST)['options']['version'], flags=flags))

    def planned(self, flags, **more):
        self.app.start(**KNOWS, **more)
        answer = self.use(flags)
        self.assertEqual((answer.get('flags'), answer['rules_now']['flags'], answer['rules_now']['line']), (flags, flags, options.line(flags, **KNOWS)), answer)
        plan = self.app.plan(self.shot())
        self.assertIn('plan', plan, plan)
        return plan

    def holds(self, plan, flags):
        """The plan meets the rules FLAGS, by the count of this file."""
        found = batches(plan['board'], plan['path'])
        first, runes = found[0], lambda some, colour: sum(len(cells) for c, cells in some if c == colour)
        self.assertEqual((plan['first_batch']['combos'], plan['combos']), (len(first), sum(map(len, found))))
        if RUNES in flags:
            number, n = int(flags[RUNES].partition(',')[0]), sum(len(cells) for _, cells in first)
            self.assertTrue(n >= number if flags[RUNES].endswith('more') else n == number, (n, flags))
        if TYPE in flags:
            colour, least = flags[TYPE].split(',')
            self.assertGreaterEqual(sum(runes(batch, colour) for batch in found), int(least))
        if EQUAL in flags:
            each = {sum(c == colour for c, _ in first) for colour in flags[EQUAL].split(',')}
            self.assertTrue(len(each) == 1 and 0 not in each, each)
        if MOST in flags:
            self.assertLessEqual(plan['combos'], int(flags[MOST]))
        return found


class Plans(Http):
    def test_each_rule_alone_and_together(self):
        for flags in ({RUNES: '13'}, {RUNES: '16,more'}, {TYPE: 'l,6'}, {EQUAL: 'w,l'}, {MOST: '2'}, {TYPE: 'l,6', EQUAL: 'w,l', MOST: '4'}, {TYPE: 'w,5', '--first-combos': '4+'}):
            with self.subTest(flags):
                plan = self.planned(flags)
                self.holds(plan, flags)
                kinds = [KIND[name] for name in ROWS if name in flags]
                self.assertEqual(plan['first_live_kind'], '+'.join(kinds))
                self.assertIn(first_live.warning(kinds), plan['warnings'])
                got = {r['rule']: r['value'] for r in plan['rules'] if r['source'] == 'the user, this wave'}
                self.assertEqual(got, rules.typed(flags))
                if MOST in flags:   # in how many falls the number holds: a field, and the first line of `warnings`
                    most = plan['at_most']
                    self.assertEqual((most['combos'], most['falls'], plan['warnings'][0]), (int(flags[MOST]), 400, f'<= {flags[MOST]} holds {most["holds"]}%'))
                    self.assertGreater(most['holds'], 80)
                else:
                    self.assertNotIn('at_most', plan)
                self.assertTrue(self.app.confirm(plan['plan'], self.shot)['go'])   # he looked, and tapped Go

    def test_the_chances_stand_in_front_of_every_other_line(self):
        """The bar of the app shows the caution, the combos and then `warnings`, and it cuts the end. The sentence of a first live kind is long: behind it he never saw `<= 4 holds 97%`, nor `\u706b stays 79%` beside
        2\u6d88 (his battle of 2026-12-27). The sentence about rules that are to check stays the first line: an app reads it by its place."""
        def short(plan):
            kept, most, wished = plan['kept'], plan.get('at_most'), plan.get('preferred')
            return [f'\u5fc3 stays {kept["stays"]}%', *([f'<= 4 holds {most["holds"]}%'] if most else []), *([f'\u6c34 {wished["cleared"]}/{wished["of"]}'] if wished else [])]
        for flags, kind in (({'--keep': 'h', '--clear-all': 'w,most', MOST: '4'}, 'most_combos'), ({'--keep': 'h', '--2-match': 'w'}, 'two_match'), ({'--keep': 'h'}, None)):
            with self.subTest(flags):
                sentence = [first_live.warning([kind])] if kind else []
                plan = self.planned(flags, enemy_read=False)
                self.assertEqual((plan['warnings'], plan['infos']), ([*short(plan), *sentence], short(plan)))
                self.assertTrue(self.app.confirm(plan['plan'], self.shot)['go'])
                plan = self.app.plan(self.shot(40, base.other_board()))   # no result came, so this is the frame after the move, and the rules are to check when one of them is about the enemy
                head = [f'rules to check ({options.line(flags, **KNOWS)}): the enemy may have changed']
                self.assertEqual((plan['rules_now']['open'], plan['warnings'][:len(short(plan)) + 1]), (True, head + short(plan)), plan)
                self.assertEqual([line for line in plan['warnings'] if line.startswith('first live use')], sentence)

    def test_a_wave_without_them_is_as_before(self):
        self.app.start(**KNOWS)
        plan = self.app.plan(self.shot())
        self.assertFalse({'first_live_kind', 'at_most'} & set(plan))

    def test_the_second_count_stops_a_plan(self):
        self.app.start(**KNOWS)
        self.use({EQUAL: 'w,l'})
        with patch.object(seam.spin_one.shield_counts, 'judged', return_value=(None, [(False, 'groups in the first batch: Water 2, Light 1', True)])):   # before any touch
            refused = self.app.plan(self.shot())['refused']
        self.assertEqual((refused['code'], refused['phone']), ('shield_count', phone_texts.TOOLS['shield_count']), refused)

    def test_auto_holds_at_each_of_them(self):
        for flags in ({RUNES: '13'}, {TYPE: 'l,6'}, {EQUAL: 'w,l'}, {MOST: '3'}):
            with self.subTest(flags):
                name, = flags
                self.app.start(mode='auto-wave', enemy_read=False, flags=flags, **KNOWS)
                self.app.post('session/wave', dict(step='same', mode='auto-wave'))
                plan = self.app.plan(self.shot())
                self.assertEqual((plan.get('first_live_kind'), plan['auto']['may_continue'], plan['auto'].get('code')), (KIND[name], False, 'first_live_kind'), plan)
                answer = self.app.confirm(plan['plan'], self.shot)
                self.assertEqual((answer['go'], answer['refused']['code'], answer['refused']['phone']), (False, 'auto_stopped', phone_texts.not_yet([KIND[name]])), answer)

    def test_enhanced_runes(self):
        """The runes of the made-up frames have no enhanced look: the reader of the tools says here which cells are enhanced."""
        self.app.start(**KNOWS)
        self.use({BRIGHT: 'w,l'})
        refused = self.app.plan(self.shot())['refused']
        self.assertEqual((refused['code'], refused['phone']), ('no_plan', 'Must clear enhanced Water is not possible: the PC sees no such rune. Tap Rules.'), refused)
        water, light = ((turn.PLAIN.index(c) % 6, turn.PLAIN.index(c) // 6) for c in 'wl')
        with patch.object(turn, 'enhanced_letters', lambda frame, cells: {cell: dict(letter=c, name=turn.NAMES[c]) for cell, c in ((water, 'w'), (light, 'l')) if cell in cells}):
            plan = self.app.plan(self.shot())
        self.assertIn('plan', plan, plan)
        at = {water, light}
        for a, b in itertools.pairwise(tuple(map(int, c.split(','))) for c in plan['path']):   # the two marks move with their runes
            at = {b if c == a else a if c == b else c for c in at}
        first = {cell for _, cells in batches(plan['board'], plan['path'])[0] for cell in cells}
        self.assertLessEqual(at, first)
        self.assertEqual((plan['first_live_kind'], plan['results']['FIRST_WAVE_HAVE_ENHANCED_RESULT']), ('enhanced_runes', 'Water:1,Light:1 ok'))

    def test_no_path_says_why(self):
        rare = min('wfgldh', key=turn.PLAIN.count)
        few, name = turn.PLAIN.count(rare), turn.NAMES[rare]
        self.assertLess(few, 3)
        self.app.start(**KNOWS)
        for flags, phone in (({TYPE: 'l,10'}, 'Light >= 10 is not possible: only 9 Light runes can clear. Tap Rules.'), ({EQUAL: ','.join(sorted(('w', rare), key='wfgldh'.index))}, f'Equal groups: only {few} {name} rune{"" if few == 1 else "s"} can clear. Tap Rules.'),
                             ({MOST: '1', '--first-wave-have': 'w,l'}, '2 colours must clear: that is 2 combos at least, and 1 may come. Tap Rules.'), ({RUNES: '30'}, None)):
            with self.subTest(flags):
                self.use(flags)
                refused = self.app.plan(self.shot())['refused']
                self.assertEqual(refused['code'], 'no_plan', refused)
                if phone:
                    self.assertEqual(refused['phone'], phone)
                else:
                    self.assertRegex(refused['phone'], r'^So many runes are not possible: \d+ can clear in the 1st batch at most\. Tap Rules\.$')

    def line(self, plan, picture):
        """The lines of the log about the shield after the move of PLAN, whose board at rest is PICTURE."""
        self.assertTrue(self.app.confirm(plan['plan'], self.shot)['go'])
        self.judged(plan['plan'], picture)
        self.app.post('session/rules', {})   # (the line is written when the answer has left: the next call on this connection waits for it)
        return [line.partition(' | ')[2] for line in self.log().splitlines() if ' | shield | ' in line]

    def test_the_line_of_the_log_after_the_move(self):
        """ONE line decides if a live move proves the rule: the numbers of the plan, the board, the HP bars."""
        met = r'^t\d+ \| shield \| \d+ Light runes, \d+ of them in the first batch \(at least 6 asked for\): met by the plan; \d combos \(at most 4 asked for\): met by the plan'
        for board, words in ((base.other_board(), r'; the runes that fell in can have made more combos: read the number on the screen \| NOT all runes that stay are where the plan has them: \d+ of \d+ \(.*\)'),
                             (None, r' \| the board did not change')):   # issue #195, L1
            line, = self.line(self.planned({TYPE: 'l,6', MOST: '4'}), self.shot(40, board))
            self.assertRegex(line, met + words + r' \| enemy HP \d+% -> \d+% \(wave same\)$')
        plan = self.planned({TYPE: 'l,6', MOST: '4'})
        line, = self.line(plan, self.shot(40, drawn(rested(plan))))   # the board that the plan leaves
        self.assertRegex(line, met + r'; the runes that fell in can have made more combos: read the number on the screen \| the runes that stay are where the plan has them: (\d+) of \1 \| enemy HP')
        self.app.start(**KNOWS)   # a move without such a rule: no line
        self.assertEqual(self.line(self.app.plan(self.shot()), self.shot(40, base.other_board())), [])

    def test_the_line_when_the_app_is_not_sure_of_its_touch(self):
        plan = self.planned({MOST: '4'})
        self.assertTrue(self.app.confirm(plan['plan'], self.shot)['go'])
        for _ in range(2):
            answer = self.app.result(plan['plan'], self.shot(40, base.other_board()), touch='uncertain')
            self.clock.forward(1.5)
        self.assertTrue(answer['settled'], answer)
        self.app.post('session/rules', {})
        self.assertRegex(self.log(), r' \| shield \| \d combos \(at most 4 asked for\): met by the plan \| the app is not sure of its touch \| enemy HP ')

    def test_a_kind_with_its_live_proof_needs_no_line(self):
        """Issue #195, L2: the look at the board comes before the next search, and takes up to a second."""
        held = {name: words for name, words in first_live.HELD.items() if name != KIND[TYPE]}
        with patch.object(first_live, 'HELD', held), patch.object(first_live, 'PROVEN', {**first_live.PROVEN, KIND[TYPE]: 'a live proof'}):
            for flags, lines in (({TYPE: 'l,6'}, 0), ({TYPE: 'l,6', MOST: '4'}, 1)):
                with self.subTest(flags), patch.object(shape_groups, 'landing', return_value=('the words about the board', None)) as looked:
                    found = self.line(self.planned(flags), self.shot(40, base.other_board()))
                    self.assertEqual((len(found), looked.call_count), (lines, lines), found)


class Calls(Http):
    def test_the_marks_of_the_panel_and_the_calls_of_before(self):
        for says, flags, marks in ((KNOWS, {RUNES: '20+'}, {RUNES: '20,more'}), (KNOWS, {TYPE: 'w,6', MOST: '4'}, {TYPE: 'w,6', MOST: '4'}), (TURNED, {RUNES: '20+'}, {RUNES: '20+'})):
            with self.subTest(flags, says=says):
                self.app.start(flags=flags, **says)
                step = self.app.post('session/wave', dict(step='same', flags=flags))
                self.assertEqual((step['flags'], step['rules_now']['flags'], step['rules_now']['line']), (flags, marks, options.line(marks, **says)), step)
                if says is KNOWS:
                    self.assertEqual(self.use(marks)['rules_now']['flags'], marks)   # Use sends them back
        self.app.start(**KNOWS)
        refused = self.use({EQUAL: 'w'})['refused']
        self.assertEqual((refused['code'], refused['option'], refused['phone']), ('rules_refused', EQUAL, "Mark two colours or more for 'Equal groups'."), refused)
        refused = self.use({MOST: '4', '--first-combos': '5+'})['refused']
        self.assertEqual((refused['option'], refused['phone']), (MOST, "At most 4 combos, and 'Combos, first batch' asks for more."), refused)

    def test_next_wave_takes_them_away(self):
        self.app.start(flags={TYPE: 'w,6', '--2-match': 'h'}, **KNOWS)
        self.assertEqual(self.app.post('session/wave', dict(step='next'))['flags'], {'--2-match': 'h'})


class Grid(grid.Grid):
    def test_under_the_green_grid(self):
        """The first batch is the only one that clears there: the runes and the combos of the first batch count, and no new rune makes a combo."""
        self.service.bridge.speeds['full'] = (('--search-ms=0', '--search-states=300000'), None)
        for flags in ({RUNES: '13'}, {TYPE: 'l,6'}, {EQUAL: 'w,l'}, {MOST: '3'}):
            with self.subTest(flags):
                name, = flags
                self.app.start(flags=flags, **KNOWS)
                plan = self.app.plan(grid.picture(0.4))
                self.assertIn('plan', plan, plan)
                first = batches(plan['board'], plan['path'])[0]
                self.assertTrue(sum(len(cells) for _, cells in first) == 13 if name == RUNES else sum(len(cells) for c, cells in first if c == 'l') >= 6 if name == TYPE else
                                sum(c == 'w' for c, _ in first) == sum(c == 'l' for c, _ in first) > 0 if name == EQUAL else len(first) == 3, (flags, first))   # (three at most, and the most that the climb finds)
                self.assertEqual((plan['first_live_kind'], grid.FIRST in plan['warnings'], 'at_most' in plan), (KIND[name], True, False), plan)

    def test_the_line_after_a_move_under_the_grid(self):
        """Issue #195, L1: only the first batch clears there. The pictures show no grid, and the plan knows it by the word of the owner."""
        self.service.bridge.speeds['full'] = (('--search-ms=0', '--search-states=300000'), None)
        self.app.start(flags={MOST: '3', '--overlay': 'grid'}, **KNOWS)
        self.assertIn('need', self.app.plan(grid.picture(None)))
        plan = self.app.plan(base.again(grid.picture(None), 2), base.again(grid.picture(None), 3))
        self.assertIn('plan', plan, plan)
        self.assertGreater(len(batches(plan['board'], plan['path'])), 1)   # without the grid a later batch clears
        self.assertTrue(self.app.confirm(plan['plan'], lambda: grid.picture(None))['go'])
        self.judged(plan['plan'], grid.picture(None, drawn(rested(plan, 1))))
        self.app.post('session/rules', {})
        self.assertRegex(self.log(), r' \| shield \| 3 combos in the first batch \(at most 3 asked for\): met by the plan \| the runes that stay are where the plan has them: (\d+) of \1 \| enemy HP ')


if __name__ == '__main__':
    unittest.main()
