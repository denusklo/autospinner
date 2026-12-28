"""Work order 177, part 2 (issue #180): the row `Shape alone, 1st batch` (`--shape-groups`: L, T or +, a number and a rune type) and the word `long_list`, the list for a panel that scrolls (PROTOCOL.md, "The long list").
The form of the row as the two sides froze it, and the three lists of before; what a value can be; the form of a rule for each app; and over HTTP, with the frames of test_bridge.py (made up: no recording, no device):
the plans, Auto (L plays, T and + wait for Go), the green grid, what is no path, the line of the log after a move. The searches: phone/test-mech.js. The second count: test_wo177_shapes.py of the tour skill."""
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
import first_live  # noqa: E402
import options  # noqa: E402
import phone_texts  # noqa: E402
import rules  # noqa: E402
import seam  # noqa: E402
import server  # noqa: E402
import shape_groups  # noqa: E402
import turn  # noqa: E402

ROW, L = '--shape-groups', '--l-groups'
TURNED, KNOWS = dict(twos_stay=True, turned_runes=True), dict(twos_stay=True, turned_runes=True, long_list=True)   # the installed app of 2026-12-27, and the app whose panel scrolls
LIST = 'options?twos_stay&turned_runes&long_list'
VALUES = [','.join((shape, number, *kind)) for shape in 'LT+' for number in '123' for kind in ('', *'wfgldh')]   # each value that the keys can make: 63
ALONE = 'A shape goes alone: clear the other rules first.'
GOES_WITH = {'--overlay': 'grid', '--move-time-ms': '2500'}
LATER = ('--first-runes', '--first-wave-have-enhanced', '--type-runes', '--equal-groups', '--most-combos')   # the rows of work order 179, below those of this order
# The shapes as a person draws them. No code of the tools.
DRAWN = {'L': ('XXX/X../X..', 'XXX/..X/..X', 'X../X../XXX', '..X/..X/XXX'), 'T': ('XXX/.X./.X.', '.X./.X./XXX', 'X../XXX/X..', '..X/XXX/..X'), '+': ('.X./XXX/.X.',)}
DRAWN = {shape: {frozenset((x, y) for y, row in enumerate(text.split('/')) for x, c in enumerate(row) if c == 'X') for text in texts} for shape, texts in DRAWN.items()}


def groups(board, path):
    """[(letter, cells)] of the first batch: the BOARD (five texts) after the finger went along PATH, by an own count."""
    cells = {(x, y): c for y, row in enumerate(board) for x, c in enumerate(row)}
    route = [tuple(map(int, c.split(','))) for c in path]
    for a, b in itertools.pairwise(route):
        assert abs(a[0] - b[0]) + abs(a[1] - b[1]) == 1
        cells[a], cells[b] = cells[b], cells[a]
    gone = {c for x, y in cells for line in ([(x, y), (x + 1, y), (x + 2, y)], [(x, y), (x, y + 1), (x, y + 2)]) if len({cells.get(c, c) for c in line}) == 1 for c in line}
    out = []
    while gone:
        todo, group = [gone.pop()], []
        while todo:
            x, y = todo.pop()
            group.append((x, y))
            near = {c for c in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)) if c in gone and cells[c] == cells[x, y]}
            gone -= near
            todo += near
        out.append((cells[group[0]], group))
    return out


def shaped(found, shape):
    """The letters of the groups of FOUND that are exactly SHAPE."""
    return [c for c, cells in found if frozenset((x - min(a for a, _ in cells), y - min(b for _, b in cells)) for x, y in cells) in DRAWN[shape]]


def refusal(flags, **knows):
    try:
        options.check(flags, **knows)
    except options.NotTaken as error:
        return error.option, phone_texts.own('rules_refused', f'{error.text}. Nothing changed')
    return None


class Lists(unittest.TestCase):
    BEFORE = {   # the hash of the whole text of each list of before, for a team list of one: a change of one letter is a change for an app that is out there. The third one is the list of part 1 of this order (14 lines)
        'options': ('cd7a8ba91921', 'b2ed2dfa16ffb999'), 'options?twos_stay': ('1f1e61b5e774', '557fdbe70485ac60'), 'options?twos_stay&turned_runes': ('e7be10855433', '92b71fef16ee2051')}

    def test_the_lists_of_before_stay_as_they_are(self):
        for name, knows in (('options', {}), ('options?twos_stay', dict(twos_stay=True)), ('options?twos_stay&turned_runes', TURNED)):
            found = options.listing('full', ['1-28'], **knows)
            version, whole = self.BEFORE[name]
            self.assertEqual((found['version'], sha256(json.dumps(found, ensure_ascii=False).encode()).hexdigest()[:16]), (version, whole), name)
            self.assertNotIn('picks', json.dumps(found))
            self.assertEqual([r['id'] for r in found['wave'] if r['id'] in (ROW, L)], [L])
        self.assertEqual(list(server.LISTS), ['/v1/' + name for name in (*self.BEFORE, LIST)])
        self.assertEqual(server.LISTS['/v1/' + LIST], KNOWS)

    def test_the_new_list_is_the_one_of_before_with_the_row_in_the_place_of_the_l_shapes(self):
        """The row letter for letter as TASK-177 has it: the app of order 178 was built against this text."""
        old, new = (options.listing('full', ['1-28'], **knows) for knows in (TURNED, KNOWS))
        types = [('w', '\u6c34'), ('f', '\u706b'), ('g', '\u6728'), ('l', '\u5149'), ('d', '\u6697'), ('h', '\u5fc3')]
        row = {'id': ROW, 'title': 'Shape alone, 1st batch', 'group': 'enemy', 'kind': 'picks', 'join': ',', 'picks': [{'id': 'shape'}, {'id': 'number', 'begin': '1'}, {'id': 'type', 'free': True}],
               'choices': [*({'value': s, 'label': s, 'pick': 'shape'} for s in ('L', 'T', '+')), *({'value': n, 'label': n, 'pick': 'number'} for n in ('1', '2', '3')),
                           *({'value': v, 'label': sign, 'pick': 'type', 'part': 'rune type'} for v, sign in types)]}
        at = [r['id'] for r in old['wave']].index(L)
        self.assertEqual(json.loads(json.dumps(new['wave'][at])), row)
        self.assertEqual([r['id'] for r in new['wave'][-len(LATER):]], list(LATER))   # work order 179: below the rows of before (test_shield_rows.py)
        self.assertEqual([r for r in new['wave'] if r['id'] not in (ROW, *LATER)], [r for r in old['wave'] if r['id'] != L])
        swap = lambda pair: {**pair, 'ids': [ROW if name == L else name for name in pair['ids']], 'phone': ALONE if L in pair['ids'] else pair['phone']}   # noqa: E731
        self.assertEqual(sorted(json.dumps(p) for p in new['not_together'] if not set(LATER) & set(p['ids'])), sorted(json.dumps(swap(p)) for p in old['not_together']))
        self.assertEqual((new['session'], new['presets']), (old['session'], old['presets']))
        self.assertEqual(len({old['version'], new['version']}), 2)

    def test_the_form_of_each_row_of_the_kind_picks(self):
        """The rules that the two sides agreed on (12-27): a row that breaks one takes the key Strategy away from the app. So a later row (order 179) is held to them here."""
        rows = [r for r in options.wave_rows(**KNOWS) if r['kind'] == 'picks']
        self.assertTrue(rows)
        for r in rows:
            with self.subTest(r['id']):
                self.assertEqual(r['room'], 'long_list')   # no app of before knows the kind
                head, *others = r['picks']
                self.assertEqual((set(head), {len({'begin', 'free'} & set(p)) for p in others} <= {1}), ({'id'}, True))
                names = [p['id'] for p in r['picks']]
                self.assertEqual([name for name, _ in itertools.groupby(c['pick'] for c in r['choices'])], names)   # all choices of a group together, in the order of the groups
                values = [c['value'] for c in r['choices']]
                self.assertTrue(len(set(values)) == len(values) and not any(r['join'] in v for v in values))
                for p in others:
                    self.assertTrue('begin' not in p or p['begin'] in [c['value'] for c in r['choices'] if c['pick'] == p['id']])
                self.assertEqual({p['id'] for p in r['picks']}, set(re.findall(r'\{(\w+)\}', r['say'])))
        self.assertLessEqual(sum(len(options.keys(r)) for r in options.wave_rows(**KNOWS)), 40)
        self.assertLessEqual(max(len(labels) for r in options.wave_rows(**KNOWS) for _, labels in options.keys(r)), 8)


class Sets(unittest.TestCase):
    def test_each_value_of_the_row(self):
        for value in VALUES:
            shape, number, *kind = value.split(',')
            flags = {ROW: value}
            self.assertEqual(options.check(flags, **KNOWS), flags)
            self.assertEqual(rules.typed(flags), {L: ','.join((number, *kind))} if shape == 'L' else flags)   # an L is the option of the proven kind, with the plan of today
            self.assertEqual(options.line(flags, **KNOWS), f'{shape} x{number}' + ''.join(f' {dict(options.COLOURS)[k]}' for k in kind))
            self.assertEqual(options.shown(flags, **KNOWS), flags)
            self.assertTrue(options.enemy(flags))
            both = {**flags, **GOES_WITH}
            self.assertEqual(options.check(both, **KNOWS), both)
            self.assertLessEqual(options._room(options.line(both, **KNOWS)), options.LINE)
            self.assertNotIn('+N', options.line(both, **KNOWS))
        self.assertEqual(len(VALUES), 63)
        self.assertEqual(options.line({ROW: 'T,2,w', **GOES_WITH}, **KNOWS), 'T x2 \u6c34 \u00b7 grid \u00b7 time 2.5 s')

    def test_what_is_no_value(self):
        for value in ('', 'T', '2', 'w', 'T,w', 'T,2,', ',T,2', 'T,2,w,h', 'T,L,2', '2,T', 'T,w,2', 'T,2,2', 'T,4', 'T,0', 'T,2,x', 't,2', 'T, 2', 'max', 'T,2,water', '++,1'):
            with self.subTest(value):
                self.assertEqual(refusal({ROW: value, '--overlay': 'grid'}, **KNOWS)[0], ROW)
                self.assertIsNone(options.picked(options.row(ROW), value))
        self.assertEqual(len(f'The PC does not take this rule: {options.title(ROW)}. The rules did not change.') <= 90, True)

    def test_it_goes_alone(self):
        for r in options.wave_rows(**KNOWS):
            if r['id'] == ROW:
                continue
            value = f'{r["before"]}{r["begin"]}' if r['kind'] == 'number' else {'--type-runes': 'w,6', '--equal-groups': 'w,f'}.get(r['id']) or GOES_WITH.get(r['id'], r['choices'][0]['value'])
            for mine in ('L,2', 'T,1,h', '+,3'):
                self.assertEqual(refusal({ROW: mine, r['id']: value}, **KNOWS), None if r['id'] in GOES_WITH else (ROW, ALONE), r['id'])
        for flags in ({ROW: 'T,1', '--first-combos': '5+'}, {ROW: 'T,1', L: '1'}, {ROW: '+,1', '--squares': '3,w'}):
            with self.assertRaisesRegex(ValueError, 'solved alone'):
                rules.check_flags(flags)

    def test_an_l_has_the_form_of_the_list_of_each_app(self):
        """`rules_now.flags`: the panel of each app marks what counts, also after a call in the form of another one."""
        for flags, new, old in (({L: '2'}, {ROW: 'L,2'}, {L: '2'}), ({ROW: 'L,2'}, {ROW: 'L,2'}, {L: '2'}), ({L: '3,w', '--overlay': 'grid'}, {ROW: 'L,3,w', '--overlay': 'grid'}, {L: '3,w', '--overlay': 'grid'}),
                                ({ROW: 'T,2'}, {ROW: 'T,2'}, {ROW: 'T,2'})):
            self.assertEqual((options.shown(flags, **KNOWS), options.shown(flags, **TURNED)), (new, old))
            self.assertEqual(rules.typed(options.shown(flags, **KNOWS)), rules.typed(flags))   # the demands are the same ones
            self.assertEqual(rules.offer(flags, own=options.own_rows(**KNOWS)), new)
        self.assertEqual(options.check({L: '2'}, **KNOWS), {L: '2'})   # a call of before is taken
        self.assertEqual(refusal({L: '2', '--keep': 'w'}, **KNOWS), (ROW, ALONE))   # with the words of the row that this app has
        self.assertEqual(refusal({L: '2', '--keep': 'w'}, **TURNED), (L, 'L shapes go alone: clear the other rules first.'))
        for knows in ({}, dict(twos_stay=True), TURNED):
            self.assertEqual(refusal({ROW: 'T,2'}, **knows)[0], ROW)   # an app without the row cannot choose it
            self.assertIsNone(options.title(ROW, knows))
        self.assertEqual((options.title(L, KNOWS), options.title(L, TURNED), options.title(ROW, KNOWS)), (None, 'L shapes alone, 1st batch', 'Shape alone, 1st batch'))


class Http(base.Http):
    """The app whose panel scrolls. The search has a fixed number of states. The board of the frames has 7 Water and 9 Light runes, and fewer than five of each other type."""
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.service.bridge.speeds['full'] = (('--search-ms=0', '--search-states=300000'), None)

    def shot(self, percent=80, board=None):
        return base.raw(base.filled(percent), board)

    def text(self):
        return sorted(self.session.folder.glob('t*.log'))[-1].read_text(encoding='utf-8-sig')

    def log(self):
        return (self.session.folder / 'actions.log').read_text(encoding='utf-8')

    def use(self, flags, name=LIST):
        return self.app.post('session/rules', dict(options=self.app.get(name)['options']['version'], flags=flags))

    def planned(self, value, **more):
        self.app.start(**KNOWS, **more)
        answer = self.use({ROW: value})
        self.assertEqual((answer.get('flags'), answer['rules_now']['flags']), ({ROW: value}, {ROW: value}), answer)
        plan = self.app.plan(self.shot())
        self.assertIn('plan', plan, plan)
        return plan

    def holds(self, plan, value):
        shape, number, *kind = value.split(',')
        found = groups(plan['board'], plan['path'])
        hits = [c for c in shaped(found, shape) if not kind or c == kind[0]]
        self.assertGreaterEqual(len(hits), int(number), (value, plan['board'], plan['path']))
        self.assertEqual(plan['first_batch']['combos'], len(found))
        return hits


class Plans(Http):
    def test_each_shape_with_a_number_and_a_type(self):
        for value in ('T,2', '+,1', 'T,1,l', 'L,2', 'L,1,w'):
            with self.subTest(value):
                plan = self.planned(value)
                hits = self.holds(plan, value)
                self.assertNotIn('first_live_kind', plan)   # each shape has its live proof (T and +: 2026-12-28)
                solver = rules.typed({ROW: value})
                self.assertEqual({r['rule']: r['value'] for r in plan['rules'] if r['source'] == 'the user, this wave'}, solver)
                self.assertEqual(plan['results'], {('L' if value[0] == 'L' else 'SHAPE') + '_GROUPS_RESULT': f'{len(hits)}/{value[2]} ok'})
                self.assertEqual(plan['rules_now']['line'], options.line({ROW: value}, **KNOWS))
                self.assertEqual([w for w in plan['warnings'] if 'first live' in w], [])
                self.assertTrue(self.app.confirm(plan['plan'], self.shot)['go'])   # he looked, and tapped Go
        with patch.object(seam.spin_one.shape_groups, 'found', return_value=(None, [])):   # the second count, before any touch
            self.use({ROW: 'T,1'})
            refused = self.app.plan(self.shot())['refused']
        self.assertEqual((refused['code'], refused['phone']), ('shape_count', phone_texts.TOOLS['shape_count']), refused)

    def test_an_l_of_the_row_is_the_l_of_before(self):
        """The same path from the row of each app, and the same kind."""
        new = self.planned('L,2')
        self.app.start(**TURNED)
        self.assertEqual(self.use({L: '2'}, 'options?twos_stay&turned_runes')['rules_now']['flags'], {L: '2'})
        old = self.app.plan(self.shot())
        self.assertEqual((new['path'], new['results'], new.get('first_live_kind')), (old['path'], old['results'], old.get('first_live_kind')))

    def test_auto_plays_each_shape_and_holds_at_one_without_a_live_proof(self):
        """T and + have their live proof since 2026-12-28. A shape whose entry comes back (after a wrong live move) holds at once, with its own words."""
        back = {**first_live.HELD, 't_shape': ('it went wrong on the phone', 'a rule for T shapes')}
        for value, held, name in (('L,1', first_live.HELD, None), ('T,1', first_live.HELD, None), ('+,1', first_live.HELD, None), ('T,1', back, 't_shape')):
            with self.subTest(value, name=name), patch.object(first_live, 'HELD', held):
                self.app.start(mode='auto-wave', enemy_read=False, flags={ROW: value}, **KNOWS)
                self.app.post('session/wave', dict(step='same', mode='auto-wave'))
                plan = self.app.plan(self.shot())
                self.assertIn('plan', plan, plan)
                self.assertEqual((plan.get('first_live_kind'), plan['auto']['may_continue'], plan['auto'].get('code')), (name, name is None, 'first_live_kind' if name else None), plan)
                answer = self.app.confirm(plan['plan'], self.shot)
                self.assertEqual((answer['go'], (answer.get('refused') or {}).get('code')), (name is None, 'auto_stopped' if name else None), answer)
                if name:
                    said = 'Auto does not play with T shapes yet. Tap Plan, look at the path, then tap Go.'
                    self.assertEqual((plan['auto']['phone'], answer['refused']['phone']), (said, said))
                    self.assertLessEqual(len(said), 90)

    def test_no_path_and_too_few_runes(self):
        rare = min('wfgldh', key=turn.PLAIN.count)   # the board of the frames: 2 Wood
        few, name = turn.PLAIN.count(rare), core.NAME[rare]
        self.assertLess(few, 5)
        self.app.start(**KNOWS)
        for value, phone in ((f'T,1,{rare}', f'This board has {few} {name} rune{"" if few == 1 else "s"}, and a T shape needs five.'), (f'L,1,{rare}', f'This board has {few} {name} rune{"" if few == 1 else "s"}, and an L shape needs five.')):
            self.use({ROW: value})
            refused = self.app.plan(self.shot())['refused']
            self.assertEqual((refused['code'], refused['phone']), ('no_plan', phone), refused)
        self.use({ROW: '+,3'})
        self.assertEqual(self.app.plan(self.shot())['refused']['phone'], 'This board has runes for 2 + shapes at most.')
        self.use({ROW: '+,2', '--move-time-ms': '1000'})   # 20 steps: too few for the two
        refused = self.app.plan(self.shot())['refused']
        self.assertEqual((refused['code'], refused['phone']), ('no_plan', 'The PC found no path with so many + shapes. Play this turn by hand.'), refused)

    def test_the_move_time_beside_it(self):   # (the green grid: the class Grid)
        self.app.start(**KNOWS)
        self.assertEqual(self.use({ROW: 'T,1', '--move-time-ms': '1500'})['rules_now']['line'], 'T x1 \u00b7 time 1.5 s')
        plan = self.app.plan(self.shot())
        self.holds(plan, 'T,1')
        self.assertLessEqual(plan['moves'], 32)
        self.assertEqual(self.app.plan(self.shot(), exclude=[plan['plan']])['refused']['code'], 'no_alternative')   # as for L: the search is fixed

    def test_the_line_of_the_log_after_the_move(self):
        """ONE line decides if a live move proves the shape: the shapes with their types and directions, the board, the HP bars."""
        def moved(value, after):
            plan = self.planned(value)
            self.assertTrue(self.app.confirm(plan['plan'], self.shot)['go'])
            answer = self.judged(plan['plan'], after)
            self.app.post('session/rules', {})   # (the line is written when the answer has left: the next call on this connection waits for it)
            return plan, answer, [line.partition(' | ')[2] for line in self.log().splitlines() if ' | shapes | ' in line]
        with patch.object(first_live, 'HELD', {**first_live.HELD, 't_shape': ('it went wrong on the phone', 'a rule for T shapes')}):   # (since 2026-12-28 T and + have their live proof)
            plan, _, lines = moved('T,1', self.shot(40, base.other_board()))
        self.assertEqual(len(lines), 1)
        self.assertRegex(lines[0], r'^t\d+ \| shapes \| the first batch of the plan has \d T \(1 asked for\): (Water|Fire|Wood|Light|Dark|Heart) (upright|upside down|on its side) at \d,\d .* \| NOT all runes that stay are where the plan has them: \d+ of \d+ \(.*\) \| enemy HP \d+% -> \d+% \(wave same\)$')
        for value in ('L,1', 'T,1', '+,1'):   # issue #195, L2: a shape with its live proof. No line, and no look at the board before the next search
            with patch.object(shape_groups, 'landing') as looked:
                _, _, lines = moved(value, self.shot(40, base.other_board()))
            self.assertEqual((lines, looked.called), ([], False), value)
        self.app.start(**KNOWS)   # a move without a shape: no line
        plan = self.app.plan(self.shot())
        self.app.confirm(plan['plan'], self.shot)
        self.judged(plan['plan'], self.shot(40, base.other_board()))
        self.app.post('session/rules', {})
        self.assertNotIn('| shapes |', self.log())


class Calls(Http):
    def test_the_word_and_the_list(self):
        self.assertEqual(self.app.get('health')['features'], ['options', 'board', 'twos_stay', 'turned_runes', 'nobody_looks', 'long_list', 'use_count'])
        self.assertEqual(self.app.get(LIST)['options'], json.loads(json.dumps(options.listing('full', **KNOWS))))
        for wrong in ('options?long_list', 'options?twos_stay&long_list', 'options?twos_stay&long_list&turned_runes', 'options?twos_stay&turned_runes&long_list=1'):
            with self.subTest(wrong), self.assertRaisesRegex(ValueError, '^404'):
                self.app.get(wrong)
        for bad in (dict(long_list=True), dict(long_list=True, twos_stay=True), dict(TURNED, long_list=1), dict(TURNED, long_list='yes')):
            with self.subTest(bad), self.assertRaisesRegex(ValueError, '^400.*long_list'):
                self.app.start(**bad)
        self.app.start(**KNOWS)
        self.assertEqual(self.session.twos.asks, KNOWS)
        self.assertIn(' long_list ', self.log())
        self.app.start(**TURNED)
        self.assertNotIn('long_list', self.log())

    def test_the_calls_of_before_and_the_marks_of_the_panel(self):
        for says, flags, marks in ((KNOWS, {L: '2'}, {ROW: 'L,2'}), (KNOWS, {L: '1,w'}, {ROW: 'L,1,w'}), (KNOWS, {ROW: 'T,2'}, {ROW: 'T,2'}), (TURNED, {ROW: 'L,2'}, {L: '2'}), (TURNED, {L: '2'}, {L: '2'})):
            with self.subTest(flags, says=says):
                self.app.start(flags=flags, **says)
                step = self.app.post('session/wave', dict(step='same', flags=flags))
                self.assertEqual((step['flags'], step['rules_now']['flags'], step['rules_now']['line']), (flags, marks, options.line(marks, **says)), step)   # `flags`: as it was sent, because the app compares the two
                if says is KNOWS:
                    self.assertEqual(self.use(marks)['rules_now']['flags'], marks)   # Use sends them back
        self.app.start(**TURNED)
        refused = self.use({ROW: 'T,2'}, 'options?twos_stay&turned_runes')['refused']   # the installed app has no such row
        self.assertEqual((refused['code'], refused['option'], refused['phone']), ('rules_refused', ROW, phone_texts.LATER['rules_refused']), refused)
        self.assertEqual(self.use({}, LIST)['refused']['code'], 'options_changed')   # nor is the long list its list
        self.app.start(**KNOWS)
        refused = self.use({ROW: 'T,4'})['refused']
        self.assertEqual((refused['option'], refused['phone']), (ROW, 'The PC does not take this rule: Shape alone, 1st batch. The rules did not change.'), refused)
        refused = self.app.post('session/wave', dict(step='same', flags={ROW: 'T,1', '--keep': 'w'}))['refused']
        self.assertEqual((refused['code'], refused['option'], refused['phone']), ('rules_refused', ROW, ALONE), refused)

    def test_next_wave_and_a_sign(self):
        """A shape is a word about ONE enemy, as L today."""
        self.app.start(flags={ROW: 'T,2,w'}, **KNOWS)
        self.assertEqual(self.app.post('session/wave', dict(step='next'))['flags'], {})
        self.app.start(mode='auto-wave', flags={ROW: 'L,1'}, enemy_read=False, **KNOWS)
        self.app.post('session/wave', dict(step='same', mode='auto-wave'))
        self.assertEqual(self.app.plan(*(base.frame(bars=None) for _ in range(3)))['refused']['code'], 'enemy_bar_unreadable')
        self.app.post('session/wave', dict(step='same', mode='auto-wave'))
        self.assertEqual(self.app.plan(self.shot())['refused']['code'], 'rules_check')


class Grid(grid.Grid):
    def test_under_the_green_grid(self):
        """The first batch is the only one that clears there, and the shapes speak of the first batch already."""
        self.service.bridge.speeds['full'] = (('--search-ms=0', '--search-states=300000'), None)
        for value in ('T,1', '+,1', 'L,1'):
            with self.subTest(value):
                self.app.start(flags={ROW: value}, **KNOWS)
                plan = self.app.plan(grid.picture(0.4))
                self.assertIn('plan', plan, plan)
                Http.holds(self, plan, value)
                self.assertEqual((plan.get('first_live_kind'), grid.FIRST in plan['warnings']), (None, True), plan)


if __name__ == '__main__':
    unittest.main()
