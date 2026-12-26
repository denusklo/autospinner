"""Work order 168: 2消, the colours that the team clears in twos (`--2-match`), in every batch, in the first one only, or in every one but the first (`--2-match-when`).

Rule: plan_replay.py on boards whose count is written by hand, against a slow count of the same rule on random boards, and against the solver's own simulator (algorithm.js) on random boards.
Check: a real plan of the solver on the board of the owner's battle of 2026-12-26; each changed line of its log is named. Places: every other place in the tools that counts lines (the replay of a
session, the fake phone, session_look, the climb under the green grid) knows the colours, and what cannot know them refuses. Options: spin.sh and the frame mode of autospin.js. No device, no recording.
"""
import json
import os
from pathlib import Path
import random
import re
import shutil
import subprocess
import tempfile
import unittest

import fake_session
import overlay_read
import plan_replay
import replay_session
import session_look
import spin_one
import turn

HERE = Path(__file__).resolve().parent
PHONE = HERE.parents[3] / 'phone'
OWNER = 'lldhhl/lghlwg/wllwwg/dwwlfl/dfhfhl'   # the board that asked for 2消
NAME = {letter: name for name, letter in plan_replay.LETTER.items()}


def board(rows):
    """{(x, y): letter} of `wwfgld/...`; `.` is an empty cell, `#` a frozen rune."""
    return {(x, y): c for y, row in enumerate(rows.split('/')) for x, c in enumerate(row) if c != '.'}


def counted(rows, two='', still=(), when='all'):
    return [(b.combos, len(b.cells)) for b in plan_replay.batches(board(rows), two, still, when)]


def node(*args, **kw):
    return subprocess.run(['node', *map(str, args)], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=170, **kw)


class Rule(unittest.TestCase):
    def test_boards_that_are_counted_by_hand(self):
        quiet = 'wfglwf/glwfgl/wfglwf/glwfgl/'   # no two runes of one colour touch in a line of three, and no Dark, no Heart
        for rows, two, want in (
                (quiet + 'hhdlwd', '', []), (quiet + 'hhdlwd', 'd', []), (quiet + 'hhdlwd', 'h', [(1, 2)]),   # a pair of Hearts: a combo only for 2消 of Heart
                (quiet + 'hhdhhd', 'h', [(2, 4)]), (quiet + 'hhhhdd', 'h', [(1, 4)]), (quiet + 'hhhhdd', 'hd', [(2, 6)]), (quiet + 'hhhddd', '', [(2, 6)]),
                ('....../....../....../.hh.../hh....', 'h', [(1, 4)]),              # two pairs that touch are one combo
                ('....../....../....../.h..../h.h...', 'h', []),                    # a corner is no line
                ('....../....../h...../h...../h.....', 'h', [(1, 3)]), ('....../....../....../h...../h.....', 'h', [(1, 2)]), ('....../....../....../h...../h.....', 'w', []),
                ('....../h...../w...../w...../h.....', 'w', [(1, 2)]), ('....../h...../w...../w...../h.....', 'wh', [(1, 2), (1, 2)]),   # the upper Heart falls on the lower one: the second batch
                ('....../....../....../h...../#h....', 'h', []), ('....../....../h...../#...../h.....', 'h', []),                     # a frozen rune stands between them
                ('....../....../....../....../hhww..', 'hw', [(2, 4)])):
            with self.subTest(rows, two=two):
                self.assertEqual(counted(rows, two), want)
        self.assertEqual(counted('....../....../....../....../hhww..', 'hw', still=(1,)), [(1, 2)])   # the thorn column 1 keeps its Heart
        self.assertEqual((plan_replay.need('h', 'hw'), plan_replay.need('f', 'hw'), plan_replay.need('h')), (2, 3, 3))

    def test_the_three_kinds_on_boards_that_are_counted_by_hand(self):
        """In every batch, in the first one only (首消 2消), in every one but the first."""
        for rows, want in (
                ('....../....../....../....../hhwfgl', ([(1, 2)], [(1, 2)], [])),                                       # a pair of Hearts that the finger leaves: the first batch
                ('....../h...../g...../g...../ghwfld', ([(1, 3), (1, 2)], [(1, 3)], [(1, 3), (1, 2)])),                   # the Hearts meet when the three Woods are gone: the second batch
                ('....../h...../g...../g...../ghwfhh', ([(2, 5), (1, 2)], [(2, 5)], [(1, 3), (2, 4)])),                   # one pair of each: `later` clears the first pair one batch later
                ('....../....../....../....../hhhwfg', ([(1, 3)], [(1, 3)], [(1, 3)]))):                                  # three clear in each kind
            self.assertEqual(tuple(counted(rows, 'h', when=when) for when in plan_replay.KINDS), want, rows)
            self.assertEqual({tuple(counted(rows, '', when=when)) for when in plan_replay.KINDS}, {tuple(counted(rows))})   # without a colour the kind says nothing
        self.assertEqual([[plan_replay.twos_in(n, 'h', when) for n in (1, 2, 3)] for when in plan_replay.KINDS], [['h', 'h', 'h'], ['h', '', ''], ['', 'h', 'h']])
        with self.assertRaises(ValueError):
            plan_replay.twos_in(1, 'h', 'second')

    @staticmethod
    def slow(cells, two):
        """The same rule in other words: a rune clears when the longest line of its colour through it is long enough; two that clear and touch are in one combo."""
        def line(x, y, dx, dy):
            return next(i for i in range(7) if cells.get((x + i * dx, y + i * dy)) != cells[x, y])
        gone = {(x, y) for x, y in cells if max(line(x, y, 1, 0) + line(x, y, -1, 0), line(x, y, 0, 1) + line(x, y, 0, -1)) - 1 >= (2 if cells[x, y] in two else 3)}
        mark = {c: c for c in gone}
        for _ in gone:
            for x, y in gone:
                mark[x, y] = min([mark[x, y]] + [mark[c] for c in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)) if c in gone and cells[c] == cells[x, y]])
        return len(set(mark.values())), gone

    def test_random_boards_against_a_slow_count_and_against_the_solver(self):
        chance, boards = random.Random(168), []
        for n in range(240):
            letters = 'wfgldh'[:chance.choice((4, 5, 6))]
            boards.append((''.join(chance.choice(letters) for _ in range(30)), ''.join(sorted(chance.sample('wfgldh', chance.choice((0, 1, 2, 3, 6))))), plan_replay.KINDS[n % 3]))
        script = (f"const {{Board, BoardSimulator}} = require({json.dumps(str(PHONE.parent / 'algorithm.js'))}); const T = 'wfgldh', out = [];"
                  "for (const [letters, two, when] of JSON.parse(require('fs').readFileSync(0, 'utf8'))) { const b = new Board();"
                  " b.fromArray([0, 1, 2, 3, 4].map(y => [...letters.slice(6 * y, 6 * y + 6)].map(c => T.indexOf(c))));"
                  " BoardSimulator.twoMatchWhen = when; const s = BoardSimulator.resolve(b, {twoMatch: two ? [...two].map(c => T.indexOf(c)) : null}), first = s.groups.slice(0, s.firstCombos).flatMap(g => g.cells.map(([x, y]) => 6 * y + x));"
                  " out.push([s.firstCombos, s.totalCombos, s.chains, first.sort((p, q) => p - q)]); } console.log(JSON.stringify(out));")
        done = node('-e', script, input=json.dumps(boards))
        self.assertEqual(done.returncode, 0, done.stderr)
        some = differ = 0
        for (letters, two, when), (first, total, chains, cells) in zip(boards, json.loads(done.stdout), strict=True):
            here = {(i % 6, i // 6): c for i, c in enumerate(letters)}
            mine = plan_replay.batches(here, two, when=when)
            with self.subTest(letters, two=two, when=when):
                self.assertEqual((mine[0].combos if mine else 0, sum(b.combos for b in mine), len(mine), sorted(6 * y + x for x, y in (mine[0].cells if mine else ()))), (first, total, chains, cells))
                self.assertEqual((mine[0].combos, mine[0].cells) if mine else (0, set()), self.slow(here, '' if when == 'later' else two))
            some += len(mine) > 1
            differ += len({sum(b.combos for b in plan_replay.batches(here, two, when=kind)) for kind in plan_replay.KINDS}) > 1
        self.assertGreater(some, 60)     # boards with a second batch: else the falling runes were not tested
        self.assertGreater(differ, 60)   # boards on which the kind of 2消 changes the count

    def test_the_colours_of_an_option_and_of_a_log(self):
        self.assertEqual([plan_replay.letters(v) for v in ('h', 'h,w', 'heart,Water', 'h,h', '', None)], ['h', 'hw', 'hw', 'h', '', ''])
        self.assertEqual(plan_replay.twos('x\n[TOS] TWO_MATCH=Water,Heart (dissolve at a run of 2)\ny'), 'wh')
        self.assertEqual(plan_replay.twos('[TOS] NO_SOLVABLE=Water (never dissolves)'), '')


class Check(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / 'board.txt'
            file.write_text('\n'.join(' '.join(row) for row in OWNER.split('/')) + '\n', encoding='utf-8')
            run = lambda *more: node(PHONE / 'autospin.js', '--board', file, '--dry', '--raw-board-log', '--workers=2', '--search-ms=0', *(() if '--search-states=400000' in more else ('--search-states=1500000',)), *more).stdout   # noqa: E731
            cls.plan, cls.other, cls.without = run('--2-match=h', '--total-combos=10+'), run('--2-match=h,w', '--first-combos=6+'), run('--first-combos=5+')
            cls.plain = run('--total-combos=10+')
            cls.kinds = {when: run('--2-match=h,w', f'--2-match-when={when}', '--combo-policy=auto', '--search-states=400000') for when in ('first', 'later')}

    def counts(self, text):
        solve = replay_session.plan_facts(text)['solve']
        return int(solve['first']), int(solve['combos'])

    def test_the_board_of_the_owner(self):
        """Without 2消 the colours of this board allow 9 combos and his enemy wants 10. With 2消 of Heart the solver finds them, and the second count says the same."""
        self.assertIn('ABORT=total-combos-infeasible at most 9 combo', self.plain)
        for text, two in ((self.plan, 'h'), (self.other, 'hw'), (self.without, '')):
            self.assertIn('[TOS] DRY_RUN=1', text)
            self.assertEqual(plan_replay.twos(text), two)
            self.assertIsNone(plan_replay.check(text, two))
        self.assertGreaterEqual(self.counts(self.plan)[1], 10)
        self.assertGreaterEqual(self.counts(self.other)[0], 6)

    def test_a_plan_of_each_kind(self):
        """The solver plans for the kind that it was told, and the second count of that kind says the same. Counted as another kind, the plan is not what the log says."""
        for when, text in self.kinds.items():
            self.assertIn('[TOS] DRY_RUN=1', text)
            self.assertEqual((plan_replay.twos(text), plan_replay.kind(text)), ('hw', when))
            self.assertIsNone(plan_replay.check(text, 'hw', when))
            for other in {*plan_replay.KINDS} - {when}:
                self.assertIn('the solver counted with 2消 for Water, Heart in ', plan_replay.check(text, 'hw', other))
            spin_one.two_match_counted(['--2-match=h,w', f'--2-match-when={when}'], text)
            with self.assertRaisesRegex(turn.Stop, '^two_match_count: '):
                spin_one.two_match_counted(['--2-match=h,w'], text)
            facts = replay_session.plan_facts(text)
            self.assertEqual((facts['twos'], facts['twos_when'], replay_session.self_check(facts)), ('hw', when, []))
            self.assertEqual(replay_session.constraints(['--2-match=h,w', f'--2-match-when={when}'], facts), [])
            self.assertEqual(len(replay_session.constraints(['--2-match=h,w'], facts)), 1)
            first = self.counts(text)[0]
            self.assertEqual(fake_session.needs_check([f'--first-combos={first}', '--2-match=h,w', f'--2-match-when={when}'], facts, facts['path'])[0], [])
            lie = session_look.left_by(session_look.release_board(text), ['Heart', 'Water'], when)
            self.assertEqual(sum(r is not None for row in lie for r in row), 30 - sum(len(b.cells) for b in plan_replay.batches(self.left(text), 'hw', when=when)))

    def test_each_line_that_differs_is_named(self):
        text, (first, total) = self.plan, self.counts(self.plan)
        cleared = re.search(r'FIRST_WAVE_CLEARED=(\S+)', text)[1]
        path = re.search(r'^\[TOS\] PATH=(.*)$', text, re.M)[1]
        row = re.search(r'^\[TOS\] BOARD_AFTER_ROW4=(\w+)', text, re.M)[1]
        cases = {
            'the wave asks for Water, Heart': (text, 'hw'), 'the wave asks for no colour': (text, ''), 'counted with 2消 for no colour': (self.without, 'h'),
            'the first batch clears other cells: ' + cleared: (text.replace(f'FIRST_WAVE_CLEARED={cleared} ', 'FIRST_WAVE_CLEARED='), 'h'),
            f'the first batch: {first} combos by the second count, {first + 1} in the plan': (text.replace(f' first={first} ', f' first={first + 1} '), 'h'),
            f'all batches: {total} combos by the second count, {total + 1} in the plan': (text.replace(f' combos={total} chains', f' combos={total + 1} chains'), 'h'),
            'the path leaves another board than the plan says: 0,4': (text.replace(f'BOARD_AFTER_ROW4={row},', f'BOARD_AFTER_ROW4={"Fire" if row != "Fire" else "Dark"},'), 'h'),
            'the path leaves another board than the plan says': (text.replace(f'PATH={path}', 'PATH=' + path.rsplit(' ', 1)[0]), 'h'),
            'the plan log is not complete': (re.sub(r'\[TOS\] BOARD_AFTER_ROW2=.*\n', '', text), 'h'),
            'the plan log does not say its combos': (text.replace(' combos=', ' groups='), 'h'),
            'runes that the second count does not know: 0,0:Light^': (text.replace('BOARD_ROW0=Light,', 'BOARD_ROW0=Light^,'), 'h'),
        }
        for says, (changed, want) in cases.items():
            with self.subTest(says):
                self.assertIn(says, plan_replay.check(changed, want) or 'no difference')
        # the same plan counted by the rule of three: another count (the sign that the second count looks at the colours)
        self.assertNotEqual(sum(b.combos for b in plan_replay.batches(self.left(text), '')), total)

    @staticmethod
    def left(text):
        return {(x, y): plan_replay.LETTER[name] for y in range(5) for x, name in enumerate(re.search(rf'BOARD_AFTER_ROW{y}=(.*)', text)[1].split(','))}

    def test_frozen_and_shielded_runes(self):
        """A frozen rune (`Fire#`, after the path `Frozen`) moves and never clears; a glass shield clears as every rune."""
        def log(rows, after, first, cells, combos):
            words = lambda rows: '\n'.join(f'{name}{y}={row}' for name, some in (('[TOS] BOARD_ROW', rows), ('[TOS] BOARD_AFTER_ROW', after)) for y, row in enumerate(some))   # noqa: E731
            return f'{words(rows)}\n[TOS] TWO_MATCH=Heart (dissolve at a run of 2)\n[TOS] SOLVE ms=1 first={first} combos={combos}\n[TOS] PATH=0,4 1,4\n[TOS] FIRST_WAVE_CLEARED={cells}\n'
        quiet = ['Water,Fire,Wood,Light,Water,Fire', 'Wood,Light,Water,Fire,Wood,Light'] * 2
        rows, after = [*quiet, 'Heart,Fire#2,Heart+,Dark,Water,Dark'], [*quiet, 'Frozen,Heart,Heart+,Dark,Water,Dark']
        self.assertIsNone(plan_replay.check(log(rows, after, 1, '1,4 2,4', 1), 'h'))
        self.assertIn('the first batch clears other cells: 1,4 2,4', plan_replay.check(log(rows, after, 0, '', 0), 'h'))
        self.assertIn('the path leaves another board', plan_replay.check(log(rows, [*quiet, 'Fire,Heart,Heart+,Dark,Water,Dark'], 1, '1,4 2,4', 1), 'h'))
        self.assertIn('the first batch clears other cells', plan_replay.check(log(rows, after, 1, '1,4 2,4', 1).replace('[TOS] SOLVE', '[TOS] NO_SOLVABLE=Heart (never)\n[TOS] SOLVE'), 'h'))
        self.assertIn('the first batch clears other cells', plan_replay.check(log(rows, after, 1, '1,4 2,4', 1).replace('[TOS] SOLVE', '[TOS] SEALED_COLS=[0,2] (thorn)\n[TOS] SOLVE'), 'h'))

    def test_a_plan_with_the_option_is_counted_before_it_goes_on(self):
        """spin_one.two_match_counted, for each plan with the option or with the line of the log; no other plan is asked."""
        good = (['--2-match=h', '--max-moves=120'], self.plan), (['--2-match=heart,water'], self.other), (['--first-combos=5+'], self.without)
        for options, text in good:
            spin_one.two_match_counted(options, text)
        spin_one.two_match_counted(['--first-combos=5+'], self.without.replace(' first=', ' first=9'))   # as before this order: nobody counts a plan without 2消 here
        for options, text in ((['--2-match=h'], self.without), (['--max-moves=120'], self.plan), (['--2-match=h'], self.plan.replace(' combos=', ' combos=1'))):
            with self.assertRaisesRegex(turn.Stop, '^two_match_count: '):
                spin_one.two_match_counted(options, text)
        source = (HERE / 'spin_one.py').read_text(encoding='utf-8')
        self.assertLess(source.index('    two_match_counted(options, '), source.index('drag.execute_plan(adb'))   # before any touch

    def test_the_replay_of_a_session_and_the_fake_phone(self):
        for text, two in ((self.plan, 'h'), (self.other, 'hw'), (self.without, '')):
            facts = replay_session.plan_facts(text)
            self.assertEqual(facts['twos'], two)
            self.assertEqual(replay_session.self_check(facts), [])
            self.assertEqual(fake_session.first_batch(facts['rows'], facts['path'], two)[1], (self.counts(text)[0], set(facts['cleared'])))
        facts = replay_session.plan_facts(self.plan)
        self.assertEqual(replay_session.constraints(['--2-match=heart', '--total-combos=10+'], facts), [])
        self.assertIn('--2-match=None (in all) but the plan clears in twos: h (in all)', replay_session.constraints(['--total-combos=10+'], facts))
        self.assertIn('--2-match=h,w (in all) but the plan clears in twos: h (in all)', replay_session.constraints(['--2-match=h,w'], facts))
        self.assertIn('re-simulation counts', ' '.join(replay_session.self_check(dict(facts, twos=''))))   # counted by three: another first batch
        first = self.counts(self.plan)[0]
        need = lambda *options: fake_session.needs_check([*options], facts, facts['path'])[3]   # noqa: E731
        self.assertEqual(need(f'--first-combos={first}+', '--2-match=h'), [])
        self.assertEqual(len(need(f'--first-combos={first}+')), 1)

    def test_what_lies_there_after_the_move(self):
        grid = session_look.release_board(self.plan)
        lie = lambda two: {(x, y): plan_replay.LETTER[r] for y, row in enumerate(session_look.left_by(grid, two)) for x, r in enumerate(row) if r}   # noqa: E731
        now, gone = self.left(self.plan), 0
        for b in plan_replay.batches(now, 'h'):
            gone += len(b.cells)
        self.assertEqual(len(lie(['Heart'])), 30 - gone)
        self.assertNotEqual(lie(['Heart']), lie(()))


class Places(unittest.TestCase):
    def test_the_climb_under_the_green_grid_ends_at_the_groups_of_the_board(self):
        """spin_one.first_batch_search stops when every rune that can form a group is used: 9 groups on the owner's board by three, 10 with 2消 of Heart (5 Hearts: two pairs)."""
        def climbed(two, when=''):
            asked = []

            def solve(options, _seconds):   # (work order 166: the rules alone first, then upward, inside one time limit)
                asked.append(int(re.search(r'\d+', options[0])[0]) if options else 0)
                text = '\n'.join(f'[TOS] BOARD_ROW{y}=' + ','.join(NAME[c] for c in row) for y, row in enumerate(OWNER.split('/'))) + (f'\n[TOS] TWO_MATCH={two} (dissolve at a run of 2)' + (f'\n[TOS] TWO_MATCH_WHEN={when}' if when else '') if two else '')
                return subprocess.CompletedProcess([], 0, f'{text}\n[TOS] SOLVE ms=1 first={max(asked[-1], 2)} combos=9\n[TOS] PATH=0,0 1,0\n[TOS] DRY_RUN=1 (no touch sent)\n'.encode())
            line = spin_one.first_batch_search(solve, 0, spin_one.time.monotonic() + 60)[1]
            self.assertEqual(asked[0], 0)
            self.assertIn('every group of the board', line)
            return asked[-1]
        letters = OWNER.replace('/', '')
        most = lambda two: sum(letters.count(c) // (2 if c in two else 3) for c in 'wfgldh')   # noqa: E731
        self.assertEqual((most(''), most('h'), most('hw')), (9, 10, 11))
        self.assertEqual((climbed(''), climbed('Heart'), climbed('Water,Heart')), (9, 10, 11))
        self.assertEqual((climbed('Heart', 'first'), climbed('Heart', 'later')), (10, 9))   # only the first batch clears there: `not 1st` never counts

    def test_an_overlay_with_a_cell_that_nobody_read_refuses(self):
        """drag.py --overlay (frost, burn, a typed grid): what an unverified cell can cost is counted by lines of three, so a plan with 2消 and such a cell is refused."""
        text = '\n'.join(f'[TOS] BOARD_ROW{y}=' + ','.join(NAME[c] for c in row) for y, row in enumerate(OWNER.split('/'))) + '\n[TOS] TWO_MATCH=Heart (dissolve at a run of 2)\n[TOS] FIRST_WAVE_CLEARED=0,0\n'
        found = overlay_read.exposure(text, [(0, 0), (1, 0)], {(5, 4)})
        self.assertTrue(found.refused)
        self.assertIn('the plan has line(s) TWO_MATCH that speak about every batch', found.why)
        self.assertFalse(overlay_read.exposure(text, [(0, 0), (1, 0)], set()).refused)


class Options(unittest.TestCase):
    @unittest.skipUnless(shutil.which('bash'), 'no bash')
    def test_spin_sh(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)

        def run(*options):
            done = subprocess.run([shutil.which('bash'), str(HERE / 'spin.sh'), str(tmp), 'twos', *options, '--dry'], capture_output=True, text=True, encoding='utf-8', errors='replace', env=dict(os.environ, TOS_SERIAL='none'), timeout=60)
            return done.stdout + done.stderr
        for value in ('h', 'h,w', 'heart', 'heart,water'):
            self.assertNotRegex(run(f'--2-match={value}'), 'Unsupported spin option|Invalid value|solved alone')
        for value in ('', 'x', 'h,', 'h;w', '2', 'h,x'):
            self.assertIn('Invalid value for --2-match', run(f'--2-match={value}'), value)
        self.assertIn('Duplicate option: --2-match', run('--2-match=h', '--2-match=w'))
        for value in ('all', 'first', 'later'):
            self.assertNotRegex(run('--2-match=h', f'--2-match-when={value}'), 'Unsupported spin option|Invalid value|Use --2-match-when')
        for value in ('', 'second', 'first,later', 'First'):
            self.assertIn('Invalid value for --2-match-when', run('--2-match=h', f'--2-match-when={value}'), value)
        self.assertIn('Use --2-match-when with --2-match', run('--2-match-when=first'))
        self.assertIn('Invalid value for --2-match', run('--2-match=h,first'))   # that form is the one of the service: rules.typed makes the two options of it
        self.assertIn('A mechanic target is solved alone: remove --2-match.', run('--l-groups=3', '--2-match=h'))

    def test_the_frame_mode_of_the_solver(self):
        """The mode that spin_one.py uses. An option of its list goes on to the picture (there is none here); every other one ends before it."""
        for option, says in (('--2-match=h', 'Incomplete turn frame'), ('--2-match-when=first', 'Incomplete turn frame'), ('--2-match-when=later', 'Incomplete turn frame'), ('--2-match-when=second', 'ordinary solver targets'), ('--2-match=heart,water', 'Incomplete turn frame'), ('--2-match=x', 'ordinary solver targets'), ('--2-match=', 'ordinary solver targets'),
                             ('--2-match', 'ordinary solver targets'), ('--2-match=h,', 'ordinary solver targets'), ('--2-match=h+w', 'ordinary solver targets')):
            for mode in ('--spin-frame', '--turn-frame'):
                done = node(PHONE / 'autospin.js', mode, '--dry', option, input='')
                self.assertIn(says, done.stderr + done.stdout, (mode, option))

    def test_the_pairs_that_the_solver_refuses(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / 'board.txt'
            file.write_text('\n'.join(' '.join(row) for row in OWNER.split('/')) + '\n', encoding='utf-8')
            for options, says in ((['--2-match=h,w', '--no-solvable=w'], 'ABORT=no-solvable-conflict Water cannot be both --2-match and --no-solvable'), (['--2-match=h', '--l-groups=1'], 'ABORT=mech-combined --2-match=h')):
                self.assertIn(says, node(PHONE / 'autospin.js', '--board', file, '--dry', '--search-states=20000', *options).stdout)


if __name__ == '__main__':
    unittest.main()
