"""Work order 179 (issue #183): the demands of five shields (`--first-runes`, `--first-wave-have-enhanced`, `--type-runes`, `--equal-groups`, `--most-combos`) in the tools around the solver.

Count: shield_counts.counted on logs of the real solver (typed boards), and each lie about them. The enhanced runes that the tools read for the solver. The green grid, the line after a move, spin.sh, the replay of a
session. The searches: phone/test-shield-demands.js. Through the service: bridge/test_shield_rows.py. No device. The class Recorded has a recorded picture (op-20261228/10d) and skips without it; the others need no recording.
"""
import contextlib
import io
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import fake_device
import plan_replay
import replay_session
import shield_counts
import spin_one
import special_cells
import turn
import turned_runes

HERE = Path(__file__).resolve().parent
SOLVER = HERE.parents[3] / 'phone' / 'autospin.js'
BOARD = 'ghddgf/hdgdwg/ghglhh/wwhlhl/lhdggh'   # an arena battle of 2026-12-09
BRIGHT = '--enhanced-cell=0,0+1,0+2,1'   # two Woods and a Heart


def solved(rows, *options):
    """The log of the real solver for the typed board ROWS (or the text of a board file)."""
    with tempfile.TemporaryDirectory() as tmp:
        board = Path(tmp) / 'board.txt'
        board.write_text(rows if '\n' in rows else '\n'.join(' '.join(row) for row in rows.split('/')) + '\n', encoding='utf-8')
        done = subprocess.run(['node', str(SOLVER), '--board', str(board), '--dry', '--raw-board-log', '--search-ms=0', '--search-states=400000', '--threads=2',
                               *([] if any(o.startswith('--max-moves=') for o in options) else ['--max-moves=57']), *options], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=120)
    return done.stdout


ASKED = (['--first-runes=13'], ['--first-runes=20+'], ['--first-wave-have-enhanced=g,h', BRIGHT], ['--type-runes=h,6'], ['--type-runes=h,6,first'], ['--equal-groups=g,h'], ['--most-combos=3'], ['--most-combos=3,first'],
         ['--type-runes=h,6', '--equal-groups=g,h', '--most-combos=4'], ['--first-runes=13', '--most-combos=5'], ['--type-runes=h,9', '--2-match=h'], ['--equal-groups=g,h', '--convert=start:5'])


class Count(unittest.TestCase):
    """The plan of the solver is counted a second time before any touch."""
    @classmethod
    def setUpClass(cls):
        cls.logs = {' '.join(options): solved(BOARD, *options) for options in ASKED}

    def refused(self, text, *options):
        with self.assertRaises(turn.Stop) as stop:
            shield_counts.counted(list(options), text)
        self.assertTrue(str(stop.exception).startswith('shield_count: the demand of the shield is counted in two ways, and they differ: '), stop.exception)
        return str(stop.exception).partition('they differ: ')[2]

    def test_a_true_plan_of_each_demand_goes_on(self):
        for options in ASKED:
            text = self.logs[' '.join(options)]
            self.assertIn('[TOS] DRY_RUN=1', text, options)
            self.assertIsNone(shield_counts.counted(options, text), options)
            problem, found = shield_counts.judged(options, text)
            self.assertIsNone(problem)
            self.assertEqual([(met, same) for met, _, same in found], [(True, True)] * len(shield_counts.asked(options)), options)
        self.assertIsNone(shield_counts.counted(['--max-moves=120', '--first-combos=5+'], 'no log at all'))   # no such demand: nothing is looked at

    def test_the_numbers_are_those_of_a_count_by_hand(self):
        """plan_replay.batches on the board of the log, without shield_counts."""
        text = self.logs['--type-runes=h,6 --equal-groups=g,h --most-combos=4']
        before, path, still, _ = plan_replay.played(text)
        board, batches = plan_replay.moved(before, path), []
        for batch in plan_replay.batches(board, '', still):
            batches.append([board[part[0]] * len(part) for part in plan_replay.parts(board, batch.cells)])
            board = plan_replay.fallen(board, batch.cells)
        hearts = [sum(g.count('h') for g in batch) for batch in batches]
        self.assertEqual([words for _, words, _ in shield_counts.judged(['--type-runes=h,6', '--equal-groups=g,h', '--most-combos=4'], text)[1]],
                         [f'{sum(hearts)} Heart runes, {hearts[0]} of them in the first batch (at least 6 asked for)', f'groups in the first batch: Wood {sum("g" in g for g in batches[0])}, Heart {sum("h" in g for g in batches[0])}',
                          f'{sum(map(len, batches))} combos (at most 4 asked for)'])

    def test_each_lie(self):
        logs = self.logs
        self.assertRegex(self.refused(logs['--first-runes=13'], '--first-runes=14'), r'^13 runes in the first batch \(14 asked for\)$')
        self.assertRegex(self.refused(logs['--first-runes=13'], '--first-runes=14+'), r'^13 runes in the first batch \(at least 14 asked for\)$')
        self.assertIn('and the plan says another number', self.refused(logs['--first-runes=13'].replace(' firstRunes=13 ', ' firstRunes=12 '), '--first-runes=13'))
        self.assertRegex(self.refused(logs['--type-runes=h,6'], '--type-runes=h,30'), r'^\d Heart runes, \d of them in the first batch \(at least 30 asked for\)$')
        self.assertIn('and the plan says another number', self.refused(re.sub(r'(TYPE_RUNES_RESULT=Heart) \d', r'\1 5', logs['--type-runes=h,6']), '--type-runes=h,6'))
        self.assertIn('and the plan says another number', self.refused(re.sub(r'(?m)^\[TOS\] TYPE_RUNES_RESULT=.*\n', '', logs['--type-runes=h,6']), '--type-runes=h,6'))
        self.assertIn('groups in the first batch: Wood ', self.refused(logs['--equal-groups=g,h'], '--equal-groups=g,f'))   # one Fire on the board: no group
        self.assertIn('and the plan says another number', self.refused(re.sub(r'(EQUAL_GROUPS_RESULT=Wood:)\d', r'\g<1>3', logs['--equal-groups=g,h']), '--equal-groups=g,h'))
        most = int(re.search(r'MOST_COMBOS_RESULT=(\d) of 3', logs['--most-combos=3'])[1])
        self.assertEqual(self.refused(logs['--most-combos=3'], f'--most-combos={most - 1}'), f'{most} combos (at most {most - 1} asked for)')
        self.assertIn('and the plan says another number', self.refused(logs['--most-combos=3'].replace(f'MOST_COMBOS_RESULT={most} of 3', f'MOST_COMBOS_RESULT={most - 1} of 3'), '--most-combos=3'))
        # issue #205, L4: too many runes for an exact number, no group of either type, and a move that clears nothing
        self.assertRegex(self.refused(logs['--first-runes=20+'], '--first-runes=13'), r'^2\d runes in the first batch \(13 asked for\)$')
        cleared = {letter for letter, _ in plan_replay.first_batch(logs['--first-runes=13'])[1]}
        one, two = [letter for letter in 'wfgldh' if letter not in cleared][:2]
        self.assertEqual(self.refused(logs['--first-runes=13'], f'--equal-groups={one},{two}'), f'groups in the first batch: {shield_counts.NAMES[one]} 0, {shield_counts.NAMES[two]} 0')
        nothing = solved('wfwfwf/glglgl/wfwfwf/glglgl/wfwfwf', '--most-combos=3', '--max-moves=2')
        self.assertIn('[TOS] MOST_COMBOS_RESULT=0 of 3 at most MISS\n', nothing)
        self.assertEqual(self.refused(nothing.replace('at most MISS', 'at most ok'), '--most-combos=3'), '0 combos (at most 3 asked for)')
        # a demand of the first batch: a later batch does not count
        said = shield_counts.judged(['--most-combos=1,first'], logs['--most-combos=3'])[1][0]
        self.assertEqual(said[1], f'{re.search(r" first=(\d+) ", logs["--most-combos=3"])[1]} combos in the first batch (at most 1 asked for)')

    def test_an_enhanced_rune_is_followed_along_the_path(self):
        text, options = self.logs[f'--first-wave-have-enhanced=g,h {BRIGHT}'], ['--first-wave-have-enhanced=g,h', BRIGHT]
        after = {tuple(map(int, c.split(','))) for c in re.search(r'^\[TOS\] ENHANCED_AFTER=((?:\d,\d ?)+)', text, re.M)[1].split()}
        self.assertEqual(shield_counts._enhanced(text), after)   # the solver says the same cells
        self.assertIn('enhanced runes in the first batch: Wood 0, Heart ', self.refused(text.replace('ENHANCED_CELLS=0,0:Wood 1,0:Heart 2,1:Wood', 'ENHANCED_CELLS=1,0:Heart 5,0:Fire'), *options))
        self.assertIn('enhanced runes in the first batch: Wood 0, Heart 0', self.refused(re.sub(r'(?m)^\[TOS\] ENHANCED_CELLS=.*\n', '', text), *options))
        self.assertIn('Water 0', self.refused(text, '--first-wave-have-enhanced=w'))
        # the tools named one Wood and one Heart rune, and the solver also knows a second Wood: that one is no enhanced rune then
        self.assertIsNone(shield_counts.counted([options[0], BRIGHT, '--enhanced-only'], text))
        only = self.refused(text, options[0], '--enhanced-cell=5,0', '--enhanced-only')
        self.assertIn('enhanced runes in the first batch: Wood 0, Heart 0', only)

    def test_only_the_cells_that_the_tools_name_are_enhanced(self):
        """The board says itself that its first rune is enhanced (as the reader of the solver does on a picture), and the tools name another one."""
        lit = '\n'.join(' '.join(row) for row in BOARD.split('/')).replace('g', 'ge', 1) + '\n'
        both, options = solved(lit, '--first-wave-have-enhanced=g', '--enhanced-cell=2,1'), ['--first-wave-have-enhanced=g', '--enhanced-cell=2,1', '--enhanced-only']
        self.assertIn('[TOS] ENHANCED_CELLS=0,0:Wood 2,1:Wood (', both)
        text = solved(lit, *options)
        self.assertIn('[TOS] ENHANCED_CELLS=2,1:Wood (', text)
        self.assertIsNone(shield_counts.counted(options, text))

    def test_a_plan_that_was_asked_for_something_else(self):
        self.assertEqual(self.refused(self.logs['--most-combos=3']), 'the solver was asked for --most-combos, and the wave is not')
        self.assertEqual(self.refused(self.logs['--type-runes=h,6 --equal-groups=g,h --most-combos=4'], '--most-combos=4', '--type-runes=h,6'), 'the solver was asked for --equal-groups, and the wave is not')
        text = self.logs['--equal-groups=g,h']
        path = re.search(r'^\[TOS\] PATH=(.*)$', text, re.M)[1]
        self.assertIn('the path leaves another board than the plan says', self.refused(text.replace(path, path.rpartition(' ')[0]), '--equal-groups=g,h'))
        self.assertEqual(self.refused('', '--equal-groups=g,h'), 'the plan log is not complete')

    def test_the_tools_ask_it_for_each_plan(self):
        source = (HERE / 'spin_one.py').read_text(encoding='utf-8')
        self.assertIn("    shield_counts.counted(options, plan.read_text(encoding='utf-8-sig'))", source)   # (played through the service: bridge/test_shield_rows.py)
        self.assertLess(source.index('shield_counts.counted(options'), source.index('drag.execute_plan('))

    def test_the_replay_of_a_session_counts_it_too(self):
        text = self.logs['--type-runes=h,6 --equal-groups=g,h --most-combos=4']
        facts, asked = replay_session.plan_facts(text), ['--type-runes=h,6', '--equal-groups=g,h', '--most-combos=4']
        self.assertEqual(replay_session.constraints(asked, facts), [])
        self.assertEqual(len(replay_session.constraints(['--type-runes=h,30', *asked[1:]], facts)), 1)
        self.assertEqual(replay_session.constraints(['--most-combos=3', '--overlay=grid'], replay_session.plan_facts(self.logs['--most-combos=3,first'])), [])


class Bright(unittest.TestCase):
    """The enhanced runes that the tools read on the planning picture go to the solver, only for a wave that asks for them."""
    def given(self, options, seen, special=(), marked=(), badges=()):
        looked = []

        def letters(frame, cells):
            looked.extend(cells)
            return {cell: dict(letter='g', name='Wood') for cell in seen if cell in cells}
        with patch.object(turn, 'enhanced_letters', letters), patch.object(special_cells, 'badges_of', lambda frame: SimpleNamespace(accepted={cell: 'g' for cell in badges})):
            return shield_counts.bright(options, 'a picture', special, marked), looked

    def test_only_with_the_demand(self):
        self.assertEqual(self.given(['--first-combos=5+'], [(1, 1)]), (['--first-combos=5+'], []))
        out, looked = self.given(['--first-wave-have-enhanced=g'], [(4, 1), (1, 1), (0, 3)], special=[(1, 1)])
        self.assertEqual(out, ['--first-wave-have-enhanced=g', '--enhanced-only', '--enhanced-cell=4,1+0,3'])   # not the cell with a mark of its own
        self.assertEqual((len(looked), (1, 1) in looked), (29, False))
        self.assertEqual(self.given(['--first-wave-have-enhanced=g', '--enhanced-cell=4,1'], [(4, 1), (0, 3)])[0], ['--first-wave-have-enhanced=g', '--enhanced-only', '--enhanced-cell=4,1+0,3'])   # each cell one time
        self.assertEqual(self.given(['--first-wave-have-enhanced=g'], [], marked={(2, 2): 'd'}, badges=[(5, 4), (1, 1)], special=[(1, 1)])[0], ['--first-wave-have-enhanced=g', '--enhanced-only', '--enhanced-cell=2,2+5,4'])
        self.assertEqual(self.given(['--first-wave-have-enhanced=g'], [])[0], ['--first-wave-have-enhanced=g', '--enhanced-only'])   # the reader names none: then none is one, whatever the solver sees
        marks = turn.merge_mark_cells(['--first-wave-have-enhanced=g', '--enhanced-cell=2,2+5,4'], {(2, 2): 'd', (0, 1): 'f'})   # what spin_one passes at the end: each cell one time
        self.assertEqual(marks, ['--first-wave-have-enhanced=g', '--enhanced-cell=2,2+5,4+0,1', '--mark-cells=0,1:f+2,2:d'])

    def test_spin_one_asks_it_before_the_solver(self):
        source = (HERE / 'spin_one.py').read_text(encoding='utf-8')
        self.assertLess(source.index('shield_counts.bright(options, frame'), source.index("cmd = ['node'"))


FIVE = [Path(os.environ.get('TOS_SHOTS') or turn.PHONE / 'screenshots') / 'op-20261228/10d' / name for name in ('p1.ref.raw', 'drag-gate-1798438900604995000.raw')]


@unittest.skipUnless(all(file.is_file() for file in FIVE), 'the recording op-20261228/10d is not on this machine (TOS_SHOTS)')
class Recorded(unittest.TestCase):
    """五屬強化盾 on the free stage, 2026-12-28 (issue #42): the first batch must clear an enhanced rune of each of five types. All 30 runes of the board are enhanced (the eye badge). That day the tools named every
    rune, and then the search ended without a path. FIVE: the picture of that plan, and the one before the touch of the move that was played (with another option)."""
    def test_five_enhanced_types_from_the_picture_to_the_end_of_the_route(self):
        run, said = Path(tempfile.mkdtemp()), io.StringIO()
        self.addCleanup(shutil.rmtree, run, True)
        phone = fake_device.FakeDevice([fake_device.Scene('x', pre=FIVE[:1], gate=FIVE[1], post=None)], advance_on_drag=False)
        with phone.installed(), fake_device.environment('FAKE0001'), contextlib.redirect_stdout(said), contextlib.redirect_stderr(said), contextlib.suppress(fake_device.RecordingEnded):
            spin_one.run(run, 'x', ['--first-wave-have-enhanced=w,f,g,l,d', '--search-ms=0', '--search-states=600000'])
        text = (run / 'x.log').read_text(encoding='utf-8-sig')
        self.assertRegex(text, r'(?m)^\[TOS\] FIRST_WAVE_HAVE_ENHANCED_RESULT=Water:\d,Fire:3,Wood:3,Light:\d,Dark:\d ok$')
        board, route, _, _ = plan_replay.played(text)
        self.assertEqual(''.join(board[x, y] for y in range(5) for x in range(6)), 'dhlwdh' 'gglhdf' 'lhhfwl' 'hdwhwg' 'wdfwll')   # read by eye that day
        self.assertEqual(len(re.search(r'(?m)^\[TOS\] ENHANCED_CELLS=(.*?) \(', text)[1].split()), 30)
        self.assertLessEqual(set('wfgld'), {letter for letter, _ in plan_replay.first_batch(text)[1]})   # (every rune is an enhanced one, so any group counts)
        self.assertEqual([cell for d in phone.drags for cell in d.cells()], route, said.getvalue()[-800:])   # the finger went down, and it took the whole route


class After(unittest.TestCase):
    """The one line that says after a live move if the demand was met."""
    def line(self, options, text, seen, frame='a picture', shown=None, **more):
        with patch.object(spin_one, 'take_grid', lambda frame: (frame, shown)), patch.object(turned_runes, 'read', lambda frame: seen):
            return shield_counts.after_move(options, text, frame, **more)

    def test_the_line(self):
        options, text = ['--most-combos=3'], solved(BOARD, '--most-combos=3')
        n = re.search(r'MOST_COMBOS_RESULT=(\d) of 3', text)[1]
        before, path, still, dead = plan_replay.played(text)
        rest = turned_runes._settled(plan_replay.moved(before, path), '', 'all', still, dead, lambda x, k: f'?{x}{k}')
        quiet = {cell: rune if rune in 'wfgldh' else None for cell, rune in rest.items()}   # the runes that stay (a new rune that was not read says nothing)
        self.assertRegex(self.line(options, text, quiet), rf'^{n} combos \(at most 3 asked for\): met by the plan; the runes that fell in can have made more combos: read the number on the screen \| the runes that stay are where the plan has them: (\d+) of \1$')
        self.assertRegex(self.line(options, text, dict(before)), rf'^{n} combos \(at most 3 asked for\): met by the plan; the runes that fell in can have made more combos: read the number on the screen \| NOT all runes that stay are where the plan has them: ')
        self.assertIsNone(self.line([], text, quiet))
        self.assertIsNone(self.line(options, '', quiet))
        both = solved(BOARD, '--type-runes=h,6', '--equal-groups=g,h')
        self.assertRegex(self.line(['--type-runes=h,6', '--equal-groups=g,h'], both, dict(plan_replay.played(both)[0])), r'^\d+ Heart runes, \d+ of them in the first batch \(at least 6 asked for\): met by the plan; groups in the first batch: '
                         r'Wood (\d), Heart \1: met by the plan \| ')

    def test_a_picture_that_decides_nothing(self):
        """Issue #195, L1: the words say why, and nothing is said about new runes."""
        options, text = ['--most-combos=3'], solved(BOARD, '--most-combos=3')
        for more, words in (({}, '; the runes that fell in can have made more combos: read the number on the screen | no still board of a battle is on the picture after the move'), (dict(why='the board did not change'), ' | the board did not change')):
            said = self.line(options, text, None, None, **more)
            self.assertTrue(said.endswith(' combos (at most 3 asked for): met by the plan' + words), said)

    def test_the_green_grid_that_the_picture_does_not_show(self):
        """Issue #195, L1: only the first batch clears there. The plan knows the grid (its picture, or the word of the owner), and the picture after the move does not show it."""
        options = ['--type-runes=h,6,first']
        text = solved(BOARD, *options)
        before, path, still, dead = plan_replay.played(text)
        rest = turned_runes._settled(plan_replay.moved(before, path), '', 'all', still, dead, lambda x, n: 'wfgldh'[(x * 5 + n * 7) % 6], last=1)
        self.assertNotEqual(rest, turned_runes._settled(plan_replay.moved(before, path), '', 'all', still, dead, lambda x, n: 'wfgldh'[(x * 5 + n * 7) % 6]))   # without the grid a later batch clears
        self.assertRegex(self.line(options, text, rest, grid=True), r' \| the runes that stay are where the plan has them: (\d+) of \1$')
        self.assertRegex(self.line(options, text, rest, shown='the grid'), r' \| the runes that stay are where the plan has them: (\d+) of \1$')
        self.assertIn(' | NOT all runes that stay are where the plan has them: ', self.line(options, text, rest))


class Places(unittest.TestCase):
    @unittest.skipUnless(shutil.which('bash'), 'no bash')
    def test_spin_sh(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)

        def said(*args):
            done = subprocess.run([shutil.which('bash'), str(HERE / 'spin.sh'), str(tmp), 'shields', *args, '--dry'], capture_output=True, text=True, encoding='utf-8', errors='replace', env=dict(os.environ, TOS_SERIAL='none'), timeout=60)
            return done.stdout + done.stderr
        for name, bad, good in (('--type-runes', ('w', 'w,0', 'w,31', 'x,5', '5,w', 'w,6,first', 'water,6'), ('w,6', 'h,30')), ('--equal-groups', ('w', 'w,', 'w,x', 'w;f'), ('w,f', 'w,f,g,l,d,h')), ('--most-combos', ('0', '21', '4+', 'max', '4,first'), ('1', '20'))):
            for value in bad:
                self.assertIn(f'Invalid value for {name}', said(f'{name}={value}'), value)
            for value in good:
                self.assertNotRegex(said(f'{name}={value}'), 'Unsupported spin option|Invalid value|solved alone')
            self.assertIn(f'A mechanic target is solved alone: remove {name}', said('--l-groups=1', f'{name}={good[0]}'))
            self.assertIn(f'`{name}=', (HERE / 'help' / 'spin.txt').read_text(encoding='utf-8'))

    def test_the_green_grid(self):
        """Only the first batch clears there: the two demands of the whole move speak of it, and the climb for the most first-batch combos ends at the number."""
        self.assertEqual(shield_counts.first_batch(['--type-runes=w,6', '--most-combos=4', '--equal-groups=w,f', '--first-runes=13', '--keep=h']), ['--type-runes=w,6,first', '--most-combos=4,first', '--equal-groups=w,f', '--first-runes=13', '--keep=h'])
        self.assertEqual(shield_counts.first_batch(['--most-combos=4,first']), ['--most-combos=4,first'])
        source = (HERE / 'spin_one.py').read_text(encoding='utf-8')
        self.assertLess(source.index('options = shield_counts.first_batch(options)'), source.index('options, floor, grid_lines = first_batch_options('))

        def solve(more, seconds):
            text = solved(BOARD, '--most-combos=3,first', '--type-runes=h,6,first', *more)
            return subprocess.CompletedProcess([], 0, stdout=text.encode())
        import time
        done, line = spin_one.first_batch_search(solve, 0, time.monotonic() + 100)
        text = done.stdout.decode()
        self.assertRegex(text, r'(?m)^\[TOS\] MOST_COMBOS_RESULT=3 of 3 at most ok$')
        self.assertRegex(line, r'the rules alone gave \d, (?:\d\+ gave \d, )*4\+ is not possible$')
        shield_counts.counted(['--most-combos=3,first', '--type-runes=h,6,first'], text)

    def test_the_combo_policy_goes_beside_them(self):
        self.assertEqual(turn.policy_flags(['--type-runes=h,6', '--equal-groups=g,h', '--most-combos=4'], True), ['--combo-policy=auto'])


if __name__ == '__main__':
    unittest.main()
