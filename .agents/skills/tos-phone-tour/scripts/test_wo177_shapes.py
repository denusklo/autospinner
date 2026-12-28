"""Work order 177 (issue #180): the shapes of five runes L, T and + (`--l-groups`, `--shape-groups`) in the tools around the solver.

Shapes: shape_groups.shape_of against shapes that are drawn here. Count: shape_groups.counted on logs of the real solver (typed boards), and each lie about them. After: the line after a move, on made boards. Places:
spin.sh, the green grid, the replay of a session, the combo policy. The searches: phone/test-mech.js. Through the service: bridge/test_shape_row.py. No device, no recording.
"""
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import plan_replay
import replay_session
import shape_groups
import spin_one
import turn
import turned_runes

HERE = Path(__file__).resolve().parent
SOLVER = HERE.parents[3] / 'phone' / 'autospin.js'
DRAWN = {   # each shape in each direction, by hand
    'XXX/.X./.X.': ('T', 'upright'), '.X./.X./XXX': ('T', 'upside down'), 'X../XXX/X..': ('T', 'on its side'), '..X/XXX/..X': ('T', 'on its side'), '.X./XXX/.X.': ('+', ''),
    'XXX/X../X..': ('L', ''), 'XXX/..X/..X': ('L', ''), 'X../X../XXX': ('L', ''), '..X/..X/XXX': ('L', ''),
    'XXXXX': None, 'X/X/X/X/X': None, 'XX/XXX': None, 'XXX/XX.': None, 'X.X/XXX': None, 'XXXX/X...': None, 'XXXX/.X..': None, 'XX./.XX/..X': None, '.XX/XX./.X.': None, 'XXX/.X.': None, 'XXXX/.X../.X..': None, 'XXX/.X./.X./.X.': None}
BOARD = 'dglhhf/gglddw/wgldlf/dwhglf/dfhgfd'   # the first board of the L shield on the phone


def cells(drawing, x0=0, y0=0):
    return [(x0 + x, y0 + y) for y, row in enumerate(drawing.split('/')) for x, c in enumerate(row) if c == 'X']


def solved(rows, *options):
    """The log of the real solver for the typed board ROWS."""
    with tempfile.TemporaryDirectory() as tmp:
        board = Path(tmp) / 'board.txt'
        board.write_text('\n'.join(' '.join(row) for row in rows.split('/')) + '\n', encoding='utf-8')
        done = subprocess.run(['node', str(SOLVER), '--board', str(board), '--dry', '--raw-board-log', '--search-ms=0', '--search-states=400000', '--max-moves=120', *options], capture_output=True, text=True,
                              encoding='utf-8', errors='replace', timeout=120)
    return done.stdout


class Shapes(unittest.TestCase):
    def test_each_shape_at_each_place(self):
        for drawing, want in DRAWN.items():
            rows = drawing.split('/')
            for y0 in range(6 - len(rows)):
                for x0 in range(7 - len(rows[0])):
                    self.assertEqual(shape_groups.shape_of(cells(drawing, x0, y0)), want, (drawing, x0, y0))

    def test_what_the_options_ask_for(self):
        for options, want in ((['--l-groups=3'], ('L', 3, '')), (['--max-moves=9', '--l-groups=1,w'], ('L', 1, 'w')), (['--shape-groups=T,2'], ('T', 2, '')), (['--shape-groups=+,3,h'], ('+', 3, 'h')), ([], None),
                              (['--squares=3,a', '--colour-runes=w,5'], None), (['--shape-groups=L,2'], None)):
            self.assertEqual(shape_groups.asked(options), want)


class Count(unittest.TestCase):
    """The plan of the solver is counted a second time before any touch."""
    ASKED = ('--l-groups=3', '--l-groups=1,l', '--shape-groups=T,1', '--shape-groups=T,2', '--shape-groups=T,3', '--shape-groups=T,1,g', '--shape-groups=+,1', '--shape-groups=+,2', '--shape-groups=+,3', '--shape-groups=+,1,d')

    @classmethod
    def setUpClass(cls):
        cls.logs = {option: solved(BOARD, option) for option in cls.ASKED}

    def refused(self, text, *options):
        with self.assertRaises(turn.Stop) as stop:
            shape_groups.counted(list(options), text)
        self.assertTrue(str(stop.exception).startswith('shape_count: the shapes of the plan are counted in two ways, and they differ: '), stop.exception)
        return str(stop.exception).partition('they differ: ')[2]

    def test_a_true_plan_of_each_shape_goes_on(self):
        for option, text in self.logs.items():
            shape, number, colour = shape_groups.asked([option])
            self.assertIsNone(shape_groups.counted([option], text), option)
            problem, groups = shape_groups.found(text, shape, colour)
            self.assertIsNone(problem)
            self.assertGreaterEqual(len(groups), number)
            said = re.search(r'^\[TOS\] (?:L|SHAPE)_GROUPS=(.*)$', text, re.M)[1].split(' ')   # the solver names the same cells
            self.assertEqual(sorted((plan_replay.LETTER[g.partition('@')[0]], sorted(g.partition('@')[2].split('+'))) for g in said), sorted((letter, sorted(f'{x},{y}' for x, y in some)) for letter, _, some in groups))
        self.assertIsNone(shape_groups.counted(['--max-moves=120'], 'no log at all'))   # no shape is asked for: nothing is looked at

    def test_each_lie(self):
        text = self.logs['--shape-groups=T,2']
        self.assertEqual(self.refused(text, '--shape-groups=T,3'), 'the first batch has 2 T group(s), and 3 are asked for')
        self.assertIn(' + group(s), and 1 are asked for', self.refused(text, '--shape-groups=+,1'))
        self.assertIn(' L group(s), and 1 are asked for', self.refused(text, '--l-groups=1'))
        types = {letter for letter, _, _ in shape_groups.found(text, 'T')[1]}
        other = next(c for c in 'wfgldh' if c not in types)
        self.assertEqual(self.refused(text, f'--shape-groups=T,1,{other}'), f'the first batch has 0 T group(s) of {shape_groups.NAMES[other]}, and 1 are asked for')
        self.assertIn('and the plan says 3 of 2', self.refused(text.replace('SHAPE_GROUPS_RESULT=2/2 ok', 'SHAPE_GROUPS_RESULT=3/2 ok'), '--shape-groups=T,2'))
        self.assertIn('and the plan says nothing', self.refused(re.sub(r'(?m)^\[TOS\] SHAPE_GROUPS_RESULT=.*\n', '', text), '--shape-groups=T,2'))
        path = re.search(r'^\[TOS\] PATH=(.*)$', text, re.M)[1]
        self.assertIn('the path leaves another board than the plan says', self.refused(text.replace(path, path.rpartition(' ')[0]), '--shape-groups=T,2'))
        self.assertIn('the first batch clears other cells', self.refused(re.sub(r'(?m)^(\[TOS\] FIRST_WAVE_CLEARED=)\d,\d ', r'\1', text), '--shape-groups=T,2'))
        self.assertEqual(self.refused('', '--shape-groups=T,2'), 'the plan log is not complete')

    def test_the_tools_ask_it_for_each_plan(self):
        source = (HERE / 'spin_one.py').read_text(encoding='utf-8')
        self.assertIn("    shape_groups.counted(options, plan.read_text(encoding='utf-8-sig'))", source)   # (played through the service: bridge/test_shape_row.py)
        self.assertLess(source.index('shape_groups.counted(options'), source.index('drag.execute_plan('))


class After(unittest.TestCase):
    """The one line that says after a live move which shapes cleared."""
    ROWS = 'lllwfg/gldfwd/wldgfh/fdgwdf/dwfhgw'

    def line(self, text, seen, frame='a picture', **more):
        with patch.object(spin_one, 'take_grid', lambda frame: (frame, None)), patch.object(turned_runes, 'read', lambda frame: seen):
            return shape_groups.after_move(text, frame, **more)

    def test_the_line(self):
        text = solved(BOARD, '--shape-groups=T,2')
        before, path, still, dead = plan_replay.played(text)
        rest = turned_runes._settled(plan_replay.moved(before, path), '', 'all', still, dead, lambda x, n: 'wfgldh'[(x * 5 + n * 7) % 6])   # new runes that make no line of their own here
        said = self.line(text, rest)
        self.assertRegex(said, r'^the first batch of the plan has 2 T \(2 asked for\): \w+ (upright|upside down|on its side) at (\d,\d ?){5}; \w+ (upright|upside down|on its side) at (\d,\d ?){5} \| the runes that stay are where the plan has them: (?P<n>\d+) of (?P=n)$')
        wrong = self.line(text, dict(before))   # the runes did not move at all
        self.assertRegex(wrong, r' \| NOT all runes that stay are where the plan has them: \d+ of \d+ \(')
        self.assertNotIn('as planned', said + wrong)   # issue #195, L1: a finger that stopped some steps early can leave the same runes, so the line says nothing about the whole path
        self.assertIn('not decided: the board after the move could not be read', self.line(text, {cell: None for cell in rest}))
        for letter, way, some in shape_groups.found(text, 'T')[1]:
            self.assertIn(f'{shape_groups.NAMES[letter]} {way} at ' + ' '.join(f'{x},{y}' for x, y in some), said)

    def test_a_picture_that_decides_nothing(self):
        """Issue #195, L1: the words say why. Nobody looks at the picture then."""
        text = solved(BOARD, '--shape-groups=T,1')
        self.assertRegex(self.line(text, None, None), r'^the first batch of the plan has 1 T \(1 asked for\): .* \| no still board of a battle is on the picture after the move$')
        self.assertRegex(self.line(text, None, None, why='the board did not change'), r'^the first batch of the plan has 1 T \(1 asked for\): .* \| the board did not change$')

    def test_a_move_without_such_a_target_has_no_line(self):
        self.assertIsNone(self.line(solved(BOARD, '--squares=3,l'), {}))
        self.assertIsNone(self.line('', {}))
        text = solved(BOARD, '--shape-groups=+,1')
        self.assertIn('the first batch of the plan has 1 + (1 asked for): ', self.line(text, {}) or self.line(text, dict(plan_replay.played(text)[0])))


class Places(unittest.TestCase):
    @unittest.skipUnless(shutil.which('bash'), 'no bash')
    def test_spin_sh(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)

        def said(*args):
            done = subprocess.run([shutil.which('bash'), str(HERE / 'spin.sh'), str(tmp), 'shapes', *args, '--dry'], capture_output=True, text=True, encoding='utf-8', errors='replace', env=dict(os.environ, TOS_SERIAL='none'), timeout=60)
            return done.stdout + done.stderr
        for bad in ('L,1', 'T', 'T,0', 'T,4', '+,1,x', 't,1', '1,T', 'T,1,', '++,1'):
            self.assertIn('Invalid value for --shape-groups', said(f'--shape-groups={bad}'), bad)
        for good in ('T,1', '+,3,h', 'T,2,w'):
            self.assertNotRegex(said(f'--shape-groups={good}'), 'Unsupported spin option|Invalid value|solved alone')
        self.assertIn('Use one of --l-groups, --shape-groups, --squares, --colour-runes.', said('--shape-groups=T,1', '--l-groups=1'))
        self.assertIn('A mechanic target is solved alone: remove --keep', said('--shape-groups=T,1', '--keep=h'))
        self.assertIn('`--shape-groups=S,N[,c]`', (HERE / 'help' / 'spin.txt').read_text(encoding='utf-8'))

    def test_the_other_tools_know_it(self):
        self.assertEqual(turn.policy_flags(['--shape-groups=T,1'], True), [])   # no combo policy beside it, as for each target that is solved alone
        self.assertEqual(spin_one.first_batch_options(['--shape-groups=+,2']), (['--shape-groups=+,2'], None, [spin_one.FIRST_BATCH_LINE]))   # the green grid: it speaks of the first batch already
        text = '[TOS] SHAPE_GROUPS_WORK states=1 of 2 ms=3 stopped_by=time (the time limit of 10000 ms from the start of the program cut the search for more combos)\n'
        self.assertEqual(replay_session.plan_facts(text)['cut_by_time'], ['SHAPE_GROUPS_WORK'])
        self.assertEqual(replay_session.plan_facts(text.replace('SHAPE_GROUPS', 'L_GROUPS'))['cut_by_time'], ['L_GROUPS_WORK'])


if __name__ == '__main__':
    unittest.main()
