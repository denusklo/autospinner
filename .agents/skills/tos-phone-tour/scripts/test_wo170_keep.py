"""Work order 170 (issue #157, "Never clear"): `--keep`: the rune types that no batch of the move clears. And issue #158 (class Prefer): `--prefer`: the wish to clear many runes of some types.

Rule: plan_replay.keeps on logs that are written by hand, and its count of what clears in each batch against a slow count of its own on random boards, and against the solver (keepOk of algorithm.js).
Check: real plans of the solver on the board of the owner's battle of 2026-12-26 and on boards with other marks; each lie of a log is named. Places: the second count before a touch (spin_one.py), the green
grid (only the first batch clears there), the replay of a session, the fake phone, an overlay. Options: spin.sh. The searches themselves: phone/test-keep-170.js. No device, no recording.
"""
import functools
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
import spin_one
import turn

HERE = Path(__file__).resolve().parent
PHONE = HERE.parents[3] / 'phone'
OWNER = 'lldhhl/lghlwg/wllwwg/dwwlfl/dfhfhl'   # ten Light runes
NAME = {letter: name for name, letter in plan_replay.LETTER.items()}


def node(*args, **kw):
    return subprocess.run(['node', *map(str, args)], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=170, **kw)


def counts(batches):
    """(combos of the first batch, combos of all batches, its cells) for a log."""
    return batches[0].combos if batches else 0, sum(b.combos for b in batches), ' '.join(f'{x},{y}' for x, y in sorted(batches[0].cells)) if batches else ''


def log(rows, path='0,4 1,4', two='', when='all', keep='', no=''):
    """A plan log of the board ROWS (`wwfgld/...`) and PATH, with the numbers that the second count makes itself: only what `keeps` adds can be wrong in it."""
    start = {(x, y): c for y, row in enumerate(rows.split('/')) for x, c in enumerate(row)}
    after = plan_replay.moved(start, [tuple(map(int, c.split(','))) for c in path.split()])
    first, total, cells = counts(plan_replay.batches(after, two, when=when))
    names = lambda some: ','.join(NAME[c] for c in some)   # noqa: E731
    lines = [f'BOARD_ROW{y}=' + names(start[x, y] for x in range(6)) for y in range(5)] + ([f'TWO_MATCH={names(two)} (dissolve at a run of 2)'] if two else []) + ([f'TWO_MATCH_WHEN={when}'] if when != 'all' else [])
    lines += ([f'KEEP={names(keep)} (no rune of these types clears)'] if keep else []) + ([f'FIRST_WAVE_NO={names(no)} (forbidden only in wave 1)'] if no else [])
    lines += [f'SOLVE ms=1 moves=1 first={first} combos={total} chains=1', f'PATH={path}'] + [f'BOARD_AFTER_ROW{y}=' + names(after[x, y] for x in range(6)) for y in range(5)] + [f'FIRST_WAVE_CLEARED={cells}', 'DRY_RUN=1 (no touch sent)']
    return '\n'.join('[TOS] ' + line for line in lines) + '\n'


# Boards after which the finger goes from 0,4 to 1,4. FIRST: three Woods clear at once. SECOND: three Woods clear, then three Hearts lie side by side. PAIR: two Hearts lie side by side from the start.
FIRST = 'wflwfl/flwflw/wflwfl/dlwflw/gdggwf'
SECOND = 'wfldfl/hlwflw/gflwfl/gdwflw/hghwfd'
PAIR = 'wflwfl/flwflw/wflwfl/dlwflw/gdgghh'
QUIET = 'wflwfl/flwflw/wflwfl/dlwflw/gdglwf'


class Rule(unittest.TestCase):
    def test_what_each_batch_clears(self):
        cleared = lambda rows, **kw: [b.colours for b in plan_replay.batches(plan_replay.moved({(x, y): c for y, row in enumerate(rows.split('/')) for x, c in enumerate(row)}, [(0, 4), (1, 4)]), **kw)]   # noqa: E731
        self.assertEqual((cleared(FIRST), cleared(SECOND), cleared(PAIR), cleared(PAIR, two='h'), cleared(PAIR, two='h', when='later'), cleared(QUIET)), (['g'], ['g', 'h'], ['g'], ['gh'], ['g', 'h'], []))

    def test_a_kept_type_clears_in_no_batch(self):
        ok = lambda rows, keep, **kw: plan_replay.keeps(log(rows, keep=keep, **kw), keep, kw.get('two', ''), kw.get('when', 'all'))   # noqa: E731
        self.assertIsNone(ok(FIRST, 'h'))
        self.assertIsNone(ok(FIRST, 'hwfld'))
        self.assertEqual(ok(FIRST, 'g'), 'batch 1 clears runes that must stay: Wood')
        self.assertEqual(ok(SECOND, 'h'), 'batch 2 clears runes that must stay: Heart')          # the first batch alone would say yes
        self.assertEqual(ok(SECOND, 'hg'), 'batch 1 clears runes that must stay: Wood')
        self.assertIsNone(ok(PAIR, 'h'))                                                          # a pair stays ...
        self.assertEqual(ok(PAIR, 'h', two='h'), 'batch 1 clears runes that must stay: Heart')   # ... and is a clear when the team clears Hearts in twos
        self.assertEqual(ok(PAIR, 'h', two='h', when='first'), 'batch 1 clears runes that must stay: Heart')
        self.assertEqual(ok(PAIR, 'h', two='h', when='later'), 'batch 2 clears runes that must stay: Heart')
        self.assertEqual(ok(QUIET, 'h'), 'the move clears nothing')

    def test_the_solver_was_asked_for_these_types(self):
        for asked, want in (('h', 'hw'), ('hw', 'h'), ('', 'h'), ('w', 'h')):
            with self.subTest(asked, want=want):
                self.assertRegex(plan_replay.keeps(log(FIRST, keep=asked), want), '^the solver was asked to keep .*, and the wave keeps ')
        self.assertEqual([plan_replay.kept(text) for text in (log(FIRST, keep='hw'), log(FIRST), '', None)], ['hw', '', '', ''])

    def test_only_the_first_batch_under_the_green_grid(self):
        first = lambda rows, keep, no: plan_replay.keeps(log(rows, no=no), keep, first_only=True)   # noqa: E731
        self.assertIsNone(first(SECOND, 'h', 'h'))      # no second batch clears there
        self.assertIsNone(first(SECOND, 'h', 'hw'))     # the wave had a rule for Water too
        self.assertEqual(first(SECOND, 'g', 'g'), 'batch 1 clears runes that must stay: Wood')
        self.assertRegex(first(SECOND, 'hw', 'h'), '^the solver was asked to keep Heart, and the wave keeps Water, Heart')
        self.assertEqual(first(QUIET, 'h', 'h'), 'the move clears nothing')

    def test_a_number_of_the_plan_that_differs(self):
        good = log(SECOND, keep='w')
        self.assertIsNone(plan_replay.keeps(good, 'w'))
        for old, new, says in ((' first=1 ', ' first=2 ', 'the first batch: 1 combos'), (' combos=2 ', ' combos=3 ', 'all batches: 2 combos'), ('PATH=0,4 1,4', 'PATH=0,4 0,3', 'the path leaves another board'),
                               ('BOARD_ROW0=Water', 'BOARD_ROW0=Water^', 'runes that the second count does not know'), ('FIRST_WAVE_CLEARED=', 'X=', 'the plan log is not complete')):
            with self.subTest(new):
                self.assertIn(says, plan_replay.keeps(good.replace(old, new), 'w') or 'nothing')

    @staticmethod
    def slow(rows, two, when):
        """The same rule in other words, on strings: what clears in each batch."""
        grid, out = [list(row) for row in rows.split('/')], []
        while True:
            now = two if when == 'all' or (when == 'first') == (not out) else ''
            at = lambda x, y: grid[y][x] if 0 <= x < 6 and 0 <= y < 5 else ' '   # noqa: E731
            run = lambda x, y, dx, dy: next(i for i in range(7) if at(x + dx * (i + 1), y + dy * (i + 1)) != at(x, y))   # noqa: E731
            gone = {(x, y) for y in range(5) for x in range(6) if at(x, y) != ' ' and 1 + max(run(x, y, 1, 0) + run(x, y, -1, 0), run(x, y, 0, 1) + run(x, y, 0, -1)) >= (2 if at(x, y) in now else 3)}
            if not gone:
                return out
            out.append(''.join(sorted({at(x, y) for x, y in gone})))
            for x in range(6):
                stay = [grid[y][x] for y in range(5) if (x, y) not in gone and grid[y][x] != ' ']
                for y, c in enumerate([' '] * (5 - len(stay)) + stay):
                    grid[y][x] = c

    def test_random_boards_against_a_slow_count_and_against_the_solver(self):
        chance, boards = random.Random(170), []
        for n in range(330):
            letters = 'wfgldh'[:chance.choice((3, 4, 5, 6))]
            boards.append((''.join(chance.choice(letters) for _ in range(30)), ''.join(sorted(chance.sample('wfgldh', chance.choice((0, 1, 2))))), plan_replay.KINDS[n % 3], ''.join(chance.sample('wfgldh', 1 + n % 3))))
        script = (f"const {{Board, BoardSimulator, keepOk}} = require({json.dumps(str(PHONE.parent / 'algorithm.js'))}); const T = 'wfgldh', out = [];"
                  "for (const [letters, two, when, keep] of JSON.parse(require('fs').readFileSync(0, 'utf8'))) { const b = new Board();"
                  " b.fromArray([0, 1, 2, 3, 4].map(y => [...letters.slice(6 * y, 6 * y + 6)].map(c => T.indexOf(c))));"
                  " BoardSimulator.twoMatchWhen = when; out.push(keepOk(BoardSimulator.resolve(b, {twoMatch: two ? [...two].map(c => T.indexOf(c)) : null}), [...keep].map(c => T.indexOf(c)))); } console.log(JSON.stringify(out));")
        done = node('-e', script, input=json.dumps(boards))
        self.assertEqual(done.returncode, 0, done.stderr)
        stay = later = 0
        for (letters, two, when, keep), solver in zip(boards, json.loads(done.stdout), strict=True):
            rows = '/'.join(letters[y * 6:y * 6 + 6] for y in range(5))
            mine = [b.colours for b in plan_replay.batches({(i % 6, i // 6): c for i, c in enumerate(letters)}, two, when=when)]
            with self.subTest(rows, two=two, when=when, keep=keep):
                self.assertEqual(mine, self.slow(rows, two, when))
                self.assertEqual(solver, bool(mine) and not set(keep) & set(''.join(mine)))
            stay += solver
            later += bool(mine) and not set(keep) & set(mine[0]) and not solver
        self.assertGreater(stay, 30)
        self.assertGreater(later, 15)   # boards on which only a later batch clears a kept type


@functools.cache
def solved():
    """(plans of the solver with kept types, {types: (log, colours in twos, their batches)}; the log of one without). One solve for each, for all tests of this file."""
    with tempfile.TemporaryDirectory() as tmp:
        def run(rows, *more):
            file = Path(tmp) / 'board.txt'
            file.write_text('\n'.join(' '.join(row.split(',') if ',' in row else row) for row in rows.split('/')) + '\n', encoding='utf-8')
            return node(PHONE / 'autospin.js', '--board', file, '--dry', '--raw-board-log', '--workers=2', '--search-ms=0', '--search-states=100000', *more).stdout
        return {
            'l': (run(OWNER, '--keep=l', '--combo-policy=auto'), '', 'all'), 'lh': (run(OWNER, '--keep=light,heart'), '', 'all'), 'w': (run(OWNER, '--keep=w', '--total-combos=5+'), '', 'all'),
            'd': (run(OWNER, '--keep=d', '--2-match=h,d'), 'hd', 'all'), 'f': (run(OWNER, '--keep=f', '--2-match=f,h', '--2-match-when=later'), 'fh', 'later'),
            'h': (run('l+,l,d,h+,h,l/l,g,h,l,w,g/w+,l,l,w,w,g/d,w#2,w,l,f,l/d,f,h,f,h,l', '--keep=h', '--shield-rule=keep_one'), '', 'all')}, run(OWNER, '--first-combos=4+')   # (the last board: shielded runes and a frozen one)


class Check(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plans, cls.without = solved()

    def test_the_plans_of_the_solver(self):
        for keep, (text, two, when) in self.plans.items():
            with self.subTest(keep):
                self.assertIn('[TOS] DRY_RUN=1', text)
                self.assertRegex(text, r'\[TOS\] KEEP_RESULT=kept \S+ ok\n')
                self.assertEqual(set(plan_replay.kept(text)), set(keep))
                self.assertIsNone(plan_replay.keeps(text, keep, two, when))
                turn.parse_plan(0, text, frozen=[(1, 3)], shielded=[(0, 0), (3, 0), (0, 2)])   # no word of a refusal in it

    def test_the_second_count_before_a_touch(self):
        """spin_one.keep_counted, for each plan with the option or with the line of the log; no other plan is asked."""
        for keep, (text, two, when) in self.plans.items():
            options = [f'--keep={",".join(keep)}'] + ([f'--2-match={",".join(two)}'] if two else []) + ([f'--2-match-when={when}'] if when != 'all' else [])
            self.assertEqual(spin_one.kept_colours(options), keep)
            spin_one.keep_counted(keep, options, text)
        spin_one.keep_counted('', ['--first-combos=4+'], self.without.replace(' first=', ' first=9'))   # without the option nobody counts here
        light = self.plans['l'][0]
        cleared = next(c for c in 'wfgdh' if c in ''.join(b.colours for b in self.batches(light)))
        lies = {'keep the types of another wave': (light, 'lw'), 'a plan without the option': (self.without, 'l'), 'the option is in the log only': (light, ''),
                'a kept type clears': (light.replace('KEEP=Light', f'KEEP={NAME[cleared]}'), cleared), 'another count': (light.replace(' combos=', ' combos=1'), 'l')}
        for what, (text, keep) in lies.items():
            with self.subTest(what), self.assertRaisesRegex(turn.Stop, '^keep_count: '):
                spin_one.keep_counted(keep, [f'--keep={",".join(keep)}'] if keep else [], text)
        source = (HERE / 'spin_one.py').read_text(encoding='utf-8')
        self.assertLess(source.index('    keep_counted(keep, options, '), source.index('drag.execute_plan(adb'))   # before any touch

    @staticmethod
    def batches(text):
        rows = {(x, y): plan_replay.LETTER[name] for y in range(5) for x, name in enumerate(re.search(rf'BOARD_AFTER_ROW{y}=(.*)', text)[1].split(','))}
        return plan_replay.batches(rows)

    def test_the_replay_of_a_session_and_the_fake_phone(self):
        text = self.plans['l'][0]
        facts = replay_session.plan_facts(text)
        self.assertEqual((facts['kept'], facts['kept_problem'], replay_session.self_check(facts)), ('l', None, []))
        self.assertEqual(replay_session.constraints(['--keep=l'], facts), [])
        self.assertEqual(len(replay_session.constraints(['--keep=l,w'], facts)), 1)
        self.assertEqual(len(replay_session.constraints(['--keep=l'], replay_session.plan_facts(self.without))), 1)
        lie = replay_session.plan_facts(text.replace(' combos=', ' combos=1'))
        self.assertIn('and the second count says: all batches', replay_session.constraints(['--keep=l'], lie)[0])
        grid = replay_session.plan_facts(self.without.replace('[TOS] SOLVE', '[TOS] FIRST_WAVE_NO_RESULT=Light:0,Dark:0 ok\n[TOS] SOLVE'))
        self.assertEqual(replay_session.constraints(['--keep=l', '--overlay=grid'], grid), [])   # the green grid: the solver was asked for the first batch
        self.assertEqual(len(replay_session.constraints(['--keep=l,w', '--overlay=grid'], grid)), 1)
        need = lambda facts, *options: fake_session.needs_check([*options], facts, facts['path'])[0]   # noqa: E731
        cleared = sorted(set(''.join(b.colours for b in self.batches(text))))
        self.assertEqual(need(facts, '--keep=l'), [])
        self.assertEqual(need(facts, f'--keep=l,{cleared[0]}'), [f'--keep=l,{cleared[0]} but the move clears {cleared[0]}'])
        second = replay_session.plan_facts(log(SECOND, keep='h'))
        self.assertEqual((need(second, '--keep=h'), need(second, '--keep=h', '--overlay=grid')), (['--keep=h but the move clears h'], []))


class Falls(unittest.TestCase):
    """天降: the share of the line KEEP_RISK of a plan against falls that are played here, by another program with other runes."""
    @staticmethod
    def stays(rows, keep, falls=800, seed=5):
        chance, stay = random.Random(seed), 0
        for _ in range(falls):
            board, old, lost = dict(rows), set(rows), False
            while not lost:
                gone = plan_replay.in_line(board)
                if not gone:
                    break
                lost = any(cell in old and board[cell] in keep for cell in gone)
                for x in range(6):
                    stay_here = [(board[x, y], (x, y) in old) for y in range(4, -1, -1) if (x, y) not in gone]
                    for n in range(5):
                        rune, was = stay_here[n] if n < len(stay_here) else (chance.choice('wfgldh'), False)
                        board[x, 4 - n] = rune
                        old.discard((x, 4 - n))
                        if was:
                            old.add((x, 4 - n))
            stay += not lost
        return stay / falls

    def test_the_share_of_the_line(self):
        for keep in ('l', 'lh', 'w'):
            text = solved()[0][keep][0]
            types, percent, falls = plan_replay.stays(text)
            rows = {(x, y): plan_replay.LETTER[name] for y in range(5) for x, name in enumerate(re.search(rf'BOARD_AFTER_ROW{y}=(.*)', text)[1].split(','))}
            with self.subTest(keep, percent=percent):
                self.assertEqual((set(types), falls), (set(keep), 400))
                self.assertAlmostEqual(percent / 100, self.stays(rows, keep), delta=0.13)   # (four standard deviations of 400 and of 800 falls)
        self.assertIsNone(plan_replay.stays('[TOS] KEEP_RESULT=kept l ok'))


class Prefer(unittest.TestCase):
    """`--prefer`: the numbers of the line PREFER_RESULT, counted again before a touch. A wish refuses no plan for what it clears."""
    def text(self, rows, types, said, two='', when='all'):
        return log(rows, two=two, when=when).replace('[TOS] DRY_RUN', f'[TOS] PREFER_RESULT={",".join(types)} {said} ok\n[TOS] DRY_RUN')

    def test_the_numbers_of_the_line(self):
        for rows, types, two, said in ((FIRST, 'g', '', '3 of 3 (first batch 3)'), (SECOND, 'h', '', '3 of 4 (first batch 0)'), (SECOND, 'gh', '', '6 of 7 (first batch 3)'), (SECOND, 'w', '', '0 of 7 (first batch 0)'),
                                       (PAIR, 'h', 'h', '2 of 2 (first batch 2)'), (QUIET, 'h', '', '0 of 0 (first batch 0)')):
            there = sum(rows.count(c) for c in types)
            said = re.sub('of \\d+', f'of {there}', said)
            with self.subTest(rows, types=types):
                self.assertIsNone(plan_replay.prefers(self.text(rows, types, said, two), types, two))
                more = re.sub(r'^\d+', lambda m: str(int(m[0]) + 1), said)
                self.assertIn('runes clear by the second count', plan_replay.prefers(self.text(rows, types, more, two), types, two))
                self.assertIn('the solver was asked to clear many of', plan_replay.prefers(self.text(rows, types, said, two), types + 'l', two))
        self.assertIn('the solver was asked', plan_replay.prefers(log(FIRST), 'g'))
        self.assertIsNone(plan_replay.prefers(self.text(SECOND, 'h', f'0 of {SECOND.count("h")} (first batch 0)'), 'h', first_only=True))   # the green grid: the first batch alone
        self.assertEqual(plan_replay.wished(self.text(SECOND, 'gh', '6 of 7 (first batch 3)')), ('gh', 6, 7, 3))

    def test_a_plan_of_the_solver_and_the_count_before_a_touch(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / 'board.txt'
            file.write_text('\n'.join(' '.join(row) for row in OWNER.split('/')) + '\n', encoding='utf-8')
            text = node(PHONE / 'autospin.js', '--board', file, '--dry', '--raw-board-log', '--workers=2', '--search-ms=0', '--search-states=100000', '--prefer=d,h', '--keep=l', '--2-match=w', '--first-combos=3+').stdout
        types, cleared, there, first = plan_replay.wished(text)
        self.assertEqual((types, there, first <= cleared <= there), ('dh', 8, True), text)
        options = ['--prefer=d,h', '--2-match=w', '--first-combos=3+']
        spin_one.prefer_counted(options, text)
        spin_one.keep_counted('l', [*options, '--keep=l'], text)
        spin_one.prefer_counted(['--first-combos=3+'], text.replace('PREFER_RESULT=', 'X='))   # without the option nobody counts
        self.assertAlmostEqual(plan_replay.wish_worth(text), cleared * float(re.search(r'one of them is worth ([\d.]+)', text)[1]))
        for lie, asked in ((text.replace(f'PREFER_RESULT=d,h {cleared} of', f'PREFER_RESULT=d,h {cleared + 1} of'), options), (text, ['--prefer=d', '--2-match=w']), (text, ['--2-match=w']), (text.replace(' combos=', ' combos=1'), options)):
            with self.assertRaisesRegex(turn.Stop, '^prefer_count: '):
                spin_one.prefer_counted(asked, lie)
        source = (HERE / 'spin_one.py').read_text(encoding='utf-8')
        self.assertLess(source.index('    prefer_counted(options, plan'), source.index('drag.execute_plan(adb'))   # before any touch

    def test_the_green_grid(self):
        self.assertEqual(spin_one.prefer_first_batch(['--prefer=w', '--keep=f']), ['--prefer=w', '--keep=f', '--prefer-when=first'])
        self.assertEqual(spin_one.prefer_first_batch(['--keep=f']), ['--keep=f'])
        self.assertIn("floor, until, wish=any(o.startswith('--prefer=') for o in options))", (HERE / 'spin_one.py').read_text(encoding='utf-8'))
        self.assertIn('first_batch_options(prefer_first_batch(keep_first_batch(options)))', (HERE / 'spin_one.py').read_text(encoding='utf-8'))

        def climb(plans, wished=None, late=(), left=60):   # PLANS: {floor: combos of the first batch}, WISHED: {the same: runes of the wish, 'rungs': (combos, runes) of the last search}; LATE: what the time ends
            board, asked = '\n'.join(f'[TOS] BOARD_ROW{y}=' + ','.join(NAME[c] for c in row) for y, row in enumerate(OWNER.split('/'))), []

            def solve(options, seconds):
                asked.append(' '.join(options))
                least = 'rungs' if '--worth-rungs=only' in options else next((int(o[15:-1]) for o in options if o.startswith('--first-combos=')), 0)
                if least in late:
                    raise subprocess.TimeoutExpired('node', seconds)
                first, runes = (wished or {}).get('rungs', (None, 0)) if least == 'rungs' else (plans.get(least), (wished or {}).get(least, 0))
                if first is None:
                    return subprocess.CompletedProcess([], 0, b'[TOS] ABORT=first-combos first=1\n')
                wish = f'\n[TOS] PREFER=Light (a wish; one of them is worth 0.5 combos, and no plan is refused for it)\n[TOS] PREFER_RESULT=l {runes} of 10 (first batch {runes}) ok' if wished is not None else ''
                return subprocess.CompletedProcess([], 0, f'{board}{wish}\n[TOS] SOLVE ms=1 first={first} combos=9\n[TOS] PATH=0,0 1,0\n[TOS] DRY_RUN=1 (no touch sent)\n'.encode())
            floor = next(iter(plans))
            done, line = spin_one.first_batch_search(solve, floor, spin_one.time.monotonic() + left, wish=wished is not None)
            found = re.search(rb'first=(\d) combos', done.stdout)
            return found and int(found[1]), line.partition(': ')[2].partition(': ')[2], asked
        self.assertEqual(climb({0: 5, 6: 6}), (6, 'the rules alone gave 5, 6+ gave 6, 7+ not found', ['', '--first-combos=6+', '--first-combos=7+']))   # without a wish: as before
        steps = ['--worth-rungs=off', '--first-combos=6+ --worth-rungs=off', '--first-combos=7+ --worth-rungs=off', '--worth-rungs=only']
        more = 'the rules alone gave 5, 6+ gave 6, 7+ not found'
        self.assertEqual(climb({0: 5, 6: 6}, {0: 4, 6: 3, 'rungs': (5, 9)}), (5, f'{more}, the path with 5 clears more of the wished runes', steps))   # 5 + 9 / 2 against 6 + 3 / 2
        self.assertEqual(climb({0: 5, 6: 6}, {0: 4, 6: 3, 'rungs': (5, 5)}), (6, more, steps))    # as much: the plan of the climb
        self.assertEqual(climb({0: 5, 6: 6}, {0: 4, 6: 3}), (6, more, steps))                     # the last search has no plan
        self.assertEqual(climb({0: 5, 6: 6}, {0: 4, 6: 3, 'rungs': (5, 9)}, late=('rungs',)), (6, more, steps))   # or no time: a wish takes nothing away
        self.assertEqual(climb({4: 5, 6: 6}, {4: 4, 6: 3, 'rungs': (4, 10)})[2][-1], '--first-combos=4+ --worth-rungs=only')   # the floor of the user holds
        self.assertEqual(climb({0: None}, {'rungs': (5, 9)}), (None, 'no plan', steps[:1]))       # a wave without a path stays one: the wish brings no other answer
        self.assertEqual(climb({0: 5, 6: 6}, {0: 4, 6: 3, 'rungs': (5, 9)}, left=1)[2], steps[:1])   # no time for another search


class Places(unittest.TestCase):
    def test_the_options_of_a_wave_under_the_green_grid(self):
        turned = spin_one.keep_first_batch
        self.assertEqual(turned(['--keep=f', '--max-moves=120']), ['--max-moves=120', '--first-wave-no=f'])
        self.assertEqual(turned(['--first-wave-no=d', '--keep=f,d']), ['--first-wave-no=d,f'])
        self.assertEqual(turned(['--first-wave-no=dark', '--keep=fire']), ['--first-wave-no=d,f'])
        for same in (['--first-wave-no=d'], ['--keep=w,f,g,l,d,h', '--max-moves=9'], []):   # all six types: no rune can clear, and the solver says it at once
            self.assertEqual(turned(same), same)
        source = (HERE / 'spin_one.py').read_text(encoding='utf-8')
        self.assertIn('first_batch_options(prefer_first_batch(keep_first_batch(options)))', source)

    def test_a_path_that_clears_nothing_under_the_grid_is_no_path(self):
        """The solver was asked for a first batch without the kept types, and a path of one step that clears nothing is such a one. It is refused with the words of the solver, and it is a proof only by count."""
        for keep, more, says in (('wfgdh', '', 'ABORT=keep-too-few '), ('wfg', '', 'ABORT=keep nothing clears in this move'), ('wfg', '--first-wave-no=d,h,w,f,g', 'ABORT=keep-too-few '), ('wfg', '--no-solvable=d,h', 'ABORT=keep-too-few ')):
            rows = 'wflwfd/flwfdw/wfdwfh/dgwfhw/gdgwfh'   # 2 Light, 5 Dark, 3 Hearts, and no line of three
            with self.subTest(keep, more=more), self.assertRaises(turn.Stop) as stop:
                spin_one.keep_counted(keep, [more] if more else [], log(rows, no=keep), only_first=True)
            self.assertIn(says, str(stop.exception))
            self.assertTrue(str(stop.exception).startswith('solver_refused:[TOS] '))
        self.assertEqual(plan_replay.left_to_clear(log('wflwfd/flwfdw/wfdwfh/dgwfhw/gdgwfh'), 'wfg'), {'d': 5, 'h': 3})
        self.assertEqual(plan_replay.left_to_clear(log('wflwfd/flwfdw/wfdwfh/dgwfhw/gdgwfh'), 'wfg', 'l', 'first'), {'d': 5, 'h': 3, 'l': 2})
        self.assertEqual(plan_replay.left_to_clear(log('wflwfd/flwfdw/wfdwfh/dgwfhw/gdgwfh'), 'wfg', 'l', 'later'), {'d': 5, 'h': 3})

    def test_the_climb_under_the_grid_ends_at_once_when_every_type_is_kept(self):
        asked = []

        def solve(options, seconds):
            asked.append(options)
            return subprocess.CompletedProcess([], 0, b'[TOS] ABORT=keep-all all six types are kept (--keep), so no rune can clear in this move (no touch sent)\n')
        self.assertIn('no plan', spin_one.first_batch_search(solve, 0, spin_one.time.monotonic() + 60)[1])
        self.assertEqual(len(asked), 1)

    def test_an_overlay_with_a_cell_that_nobody_read_refuses(self):
        text = '\n'.join(f'[TOS] BOARD_ROW{y}=' + ','.join(NAME[c] for c in row) for y, row in enumerate(OWNER.split('/'))) + '\n[TOS] KEEP_RESULT=kept l ok\n[TOS] FIRST_WAVE_CLEARED=0,0\n'
        found = overlay_read.exposure(text, [(0, 0), (1, 0)], {(5, 4)})
        self.assertTrue(found.refused)
        self.assertIn('the plan has line(s) KEEP_RESULT that speak about every batch', found.why)

    @unittest.skipUnless(shutil.which('bash'), 'no bash')
    def test_spin_sh(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)

        def run(*options):
            done = subprocess.run([shutil.which('bash'), str(HERE / 'spin.sh'), str(tmp), 'keep', *options, '--dry'], capture_output=True, text=True, encoding='utf-8', errors='replace', env=dict(os.environ, TOS_SERIAL='none'), timeout=60)
            return done.stdout + done.stderr
        for value in ('h', 'h,w', 'fire', 'fire,water', 'w,f,g,l,d,h'):
            self.assertNotRegex(run(f'--keep={value}'), 'Unsupported spin option|Invalid value|solved alone')
        for value in ('', 'x', 'h,', '2', 'f,first'):
            self.assertIn('Invalid value for --keep', run(f'--keep={value}'), value)
        self.assertIn('Duplicate option: --keep', run('--keep=h', '--keep=w'))
        self.assertIn('A mechanic target is solved alone: remove --keep.', run('--l-groups=3', '--keep=h'))
        for value in ('h', 'fire,water', 'w,f,g,l,d,h'):
            self.assertNotRegex(run(f'--prefer={value}', '--keep=l'), 'Unsupported spin option|Invalid value|solved alone')
        for value in ('', 'x', 'f,most'):
            self.assertIn('Invalid value for --prefer', run(f'--prefer={value}'), value)
        self.assertIn('A mechanic target is solved alone: remove --prefer.', run('--l-groups=3', '--prefer=h'))
        for option in ('--keep', '--prefer'):
            self.assertIn(option, (HERE / 'help' / 'spin.txt').read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
