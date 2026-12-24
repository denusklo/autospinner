"""Work order 131 (issues #5 and #4): the replay of the recorded cases (replay131.py) and its typed fixtures.

Core tests (no recording needed): the fixture of the recorded P2 moves is well formed and `node phone/convert-start.js --replay-recorded` gives the expected row for every move;
the helpers of replay131.py. Recorded tests (2, SKIPPED when phone/screenshots/preset-run/s2, sun-play and sat-1212/relic are not on the machine): the boards of the fixture are
what the real reader reads from the recordings today, cell by cell, and the recorded board with a shape plate and the GO and END marks goes through the readers and the planner.
No phone, no adb, no touch. No wall-clock assertion: the searches of the shape part run on the work clock, the conversion replay counts work.
"""
import io
import json
from pathlib import Path
import subprocess as sp
import sys
import unittest
from contextlib import redirect_stdout

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(HERE))
import replay131

SHOTS = replay131.shots()
HAVE = SHOTS is not None and (SHOTS / 'sat-1212' / 'relic' / '360-3.png').is_file()
TOKEN = {'w', 'f', 'g', 'l', 'd', 'h'}


class Core(unittest.TestCase):
    def setUp(self):
        self.fixture = json.loads(replay131.FIXTURE.read_text(encoding='utf-8'))

    def test_fixture_is_typed_boards_only(self):
        moves = self.fixture['moves']
        self.assertEqual([m['name'] for m in moves], [m[0] for m in replay131.MOVES])
        for m in moves:
            for key in ('before', 'after'):
                if m[key] is None:
                    self.assertIn(m['name'], replay131.NO_AFTER)
                    continue
                self.assertEqual(len(m[key]), 5, m['name'])
                for row in m[key]:
                    tokens = row.split()
                    self.assertEqual(len(tokens), 6, m['name'])
                    for t in tokens:
                        self.assertIn(t[0], TOKEN)
                        self.assertIn(t[1:], ('', '*', 'e'), f'{m["name"]}: {t}')
            cells = m['path'].split()
            self.assertGreaterEqual(len(cells), 2)
            for a, b in zip(cells, cells[1:]):
                (ax, ay), (bx, by) = (map(int, a.split(',')), map(int, b.split(',')))
                self.assertEqual(abs(ax - bx) + abs(ay - by), 1, f'{m["name"]}: {a} to {b}')
            self.assertIn(m['link'], ('usb', 'wifi'))
            self.assertIn(m['expect'], ('reproduced', 'not-reproduced', 'no-settled-board'))
        self.assertEqual(sum(m['expect'] == 'reproduced' for m in moves), 6)
        self.assertEqual([m['name'] for m in moves if m['expect'] == 'not-reproduced'], ['sun-play/c1'])
        self.assertEqual([m['name'] for m in moves if m['link'] == 'usb' and m['expect'] == 'reproduced'], ['preset-run/s2/t1', 'preset-run/s2/c1', 'preset-run/s2/c2', 'preset-run/s2/c3'])

    def test_node_table_of_the_fixture(self):
        done = sp.run(['node', str(ROOT / 'phone' / 'convert-start.js'), '--replay-recorded'], capture_output=True, text=True, cwd=ROOT, timeout=170)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        lines = [line for line in done.stdout.splitlines() if line.startswith('CONVERT_REPLAY')]
        self.assertEqual(len(lines), 9)
        self.assertEqual(sum('result=reproduced cells=30/30' in line for line in lines), 6)
        self.assertEqual(sum('result=NOT-reproduced' in line for line in lines), 1)
        self.assertEqual(sum('result=no-settled-board' in line for line in lines), 2)
        self.assertIn('move=sun-play/c1 link=wifi model=rule result=NOT-reproduced kept_in_place=19/21', done.stdout)

    def test_a_wrong_expectation_fails_the_table(self):
        moves = [dict(m) for m in self.fixture['moves'] if m['name'] == 'sun-play/c1']
        moves[0]['expect'] = 'reproduced'
        done = sp.run(['node', str(ROOT / 'phone' / 'convert-start.js'), '--replay-recorded', '-'], input=json.dumps(dict(moves=moves)), capture_output=True, text=True, cwd=ROOT, timeout=170)
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)

    def test_helpers(self):
        tokens = ['w', 'w', 'f', 'g', 'l', 'd'] * 5
        self.assertEqual(replay131.rows_of(tokens)[0], 'w w f g l d')
        self.assertTrue(replay131.has_run(tokens), 'six columns of one colour are runs')
        settled = [t for row in self.fixture['moves'][0]['after'] for t in row.split()]
        self.assertFalse(replay131.has_run(settled))
        self.assertTrue(replay131.has_run(['d*', 'd', 'de'] + settled[3:]), 'the look does not matter for a run')

    def test_shape_fixture(self):
        shape = json.loads(replay131.SHAPE_FIXTURE.read_text(encoding='utf-8'))
        self.assertEqual(len(shape['rows']), 5)
        self.assertEqual(shape['mask'], '3,0;3,1;3,2;3,3;3,4')
        self.assertEqual((shape['start'], shape['end']), ('2,0', '0,4'))
        self.assertEqual(shape['rows'][0].split()[2], 'd', 'the GO cell holds a Dark rune (the skill text: Dark first)')


@unittest.skipUnless(HAVE, 'the recordings (phone/screenshots/preset-run/s2, sun-play, sat-1212/relic) are not on this machine')
class Recorded(unittest.TestCase):
    def test_fixture_equals_the_recordings_and_every_move_gives_its_row(self):
        out = io.StringIO()
        with redirect_stdout(out):
            code = replay131.main(['--part', 'convert', '--corners'])
        text = out.getvalue()
        self.assertEqual(code, 0, text)
        self.assertIn('fixture equals the recordings: yes', text)
        self.assertIn("corner question sun-play/c1: reproduced when the cell of one move is not touched: [{'move': 11, 'cell': '3,0', 'fell': 0}]", text)
        self.assertIn('video h1.mp4 frame 207: route cells d* ? d* d* d* d* d* d* ? ? f', text)

    def test_recorded_board_with_a_shape_and_both_marks(self):
        out = io.StringIO()
        with redirect_stdout(out):
            facts = replay131.shape_goend(SHOTS)
        self.assertEqual({k: v for k, v in facts.items() if k.startswith('ok_') and not v}, {}, out.getvalue())
        self.assertEqual((facts['go'], facts['end']), ((2, 0), (0, 4)))
        self.assertEqual(facts['reader_plain_cells'], 29)
        self.assertEqual(facts['reader_other_cells'], {'2,0': 'Dark+'}, 'the GO tag is on a Dark rune: the reader does not call that cell plain')
        self.assertIn('Uncertain or modified puzzle cell 2,0', facts['before_error'])
        self.assertLessEqual(facts['plan']['moves'], 30)


if __name__ == '__main__':
    unittest.main()
