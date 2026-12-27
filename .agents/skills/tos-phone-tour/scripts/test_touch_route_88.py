"""Work order 88: a touch route plan goes through the gate checks of drag.py, and touch_budget.py takes its numbers from route_limit.py.

Offline. The plan logs come from `node phone/autospin.js --board FILE --dry --raw-board-log --touch-route ...` on constructed boards.
What the game counts as a touch is NOT tested here (it is not proven): only the log, the swap simulation, the gate checks and the schedule.
"""
import contextlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import drag
import plan_replay
import route_limit
import touch_budget
import touch_profile

# work order 106 (issue #74): the folders that this module makes with tempfile.mkdtemp() are removed when it ends
import scratch  # noqa: E402
setUpModule, tearDownModule = scratch.module_fixtures(children=True)  # touch-mode.js (live tool) makes twophase88-* folders in the temp folder

ROOT = HERE.parents[3]
NODE = shutil.which('node')
BOARD = ['lgdhwl', 'hhdgwf', 'dwwhdh', 'hldlhl', 'wwflwd']   # w f g l d h as rows of letters
NAMES = dict(w='Water', f='Fire', g='Wood', l='Light', d='Dark', h='Heart')


def autospin(*args):
    with tempfile.TemporaryDirectory() as tmp:
        board = Path(tmp) / 'board.txt'
        board.write_text('\n'.join(' '.join(row) for row in BOARD) + '\n')
        done = subprocess.run([NODE, str(ROOT / 'phone' / 'autospin.js'), '--board', str(board), '--dry', '--raw-board-log', '--workers', '1', *args],
                              capture_output=True, text=True, encoding='utf-8', cwd=str(ROOT), timeout=120)
    return done.stdout + done.stderr


@unittest.skipUnless(NODE, 'node is needed')
class TouchPlanGate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = autospin('--touch-route', '--touch-cols', '0:34,1:34,5:34', '--touch-budget', '120', '--touch-budget-source', 'test_touch_route_88')

    def test_plan_log_is_accepted_by_plan_test(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan = Path(tmp) / 'plan.txt'
            plan.write_text(self.text, encoding='utf-8')
            done = subprocess.run([sys.executable, str(HERE / 'drag.py'), '--plan-test', str(plan)], capture_output=True, text=True, timeout=60)
        self.assertEqual((done.returncode, done.stdout.strip()), (0, 'accept'), done.stdout + done.stderr)

    def test_plan_test_plays_the_path(self):
        """Issue #163: `--plan-test` said `accept` to a log whose PATH does not lead to its own BOARD_AFTER_ROW lines (only the check before the touch stopped it)."""
        path, first, last = (re.search(rf'^\[TOS\] {name}=(.*)$', self.text, re.M)[1] for name in ('PATH', 'BOARD_ROW0', 'BOARD_AFTER_ROW4'))
        other = ('Fire' if not last.startswith('Fire') else 'Dark') + last[last.index(','):]
        marked = self.text.replace(f'BOARD_ROW0={first}', 'BOARD_ROW0=' + first.replace('Light', 'Light*', 1)).replace(f'BOARD_AFTER_ROW4={last}', f'BOARD_AFTER_ROW4={last}+')
        with tempfile.TemporaryDirectory() as tmp:
            for name, text, words in (
                    ('a path without its last step', self.text.replace(path, path.rpartition(' ')[0]), 'the path leaves another board than the plan says: '),
                    ('another board after the move', self.text.replace(f'BOARD_AFTER_ROW4={last}', f'BOARD_AFTER_ROW4={other}'), f'the plan says: 0,4:{last.partition(",")[0]}/{other.partition(",")[0]}. No touch.'),
                    ('a board without a row', re.sub(r'\[TOS\] BOARD_ROW2=.*\n', '', self.text), 'the plan log is not complete'),
                    ('marks behind the colours', marked, None), ('a cell without a rune that anybody knows', self.text.replace(f'BOARD_AFTER_ROW4={last}', 'BOARD_AFTER_ROW4=Hurricane' + last[last.index(','):]), None), ('no board after the move', re.sub(r'\[TOS\] BOARD_AFTER_ROW.*\n', '', self.text), None)):
                plan = Path(tmp) / 'plan.txt'
                plan.write_text(text, encoding='utf-8')
                with self.subTest(name), contextlib.redirect_stdout(io.StringIO()) as out:
                    self.assertNotEqual(text, self.text)
                    if words:
                        self.assertRaisesRegex(ValueError, re.escape(words), drag.main, ['--plan-test', str(plan)])
                    else:
                        self.assertEqual((drag.main(['--plan-test', str(plan)]), out.getvalue().strip()), (0, 'accept'))

    def test_plan_test_knows_the_runes_that_turn_on_the_way(self):
        for convert in ('wood:5', 'wood:max', 'start:3'):
            text = autospin('--convert', convert)
            self.assertRegex(text, r'CONVERT_TARGET=')
            self.assertIsNone(plan_replay.leads(text, drag.route(text)), convert)
            self.assertIsNotNone(plan_replay.leads(re.sub(r'CONVERT_TARGET=.*', '', text), drag.route(text)), convert)   # without the rule the path leaves another board

    def test_release_rows_of_the_gate_equal_the_after_drag_board(self):
        path = drag.route(self.text)
        self.assertLessEqual(len(path) - 1, 120)
        rows = drag.release_rows(self.text, path)
        self.assertIsNotNone(rows)
        after = [row.split('=', 1)[1] for row in self.text.splitlines() if row.startswith('[TOS] BOARD_AFTER_ROW')]
        letters = {v: k for k, v in NAMES.items()}
        self.assertEqual(rows, [''.join(letters[c] for c in row.split(',')) for row in after])

    def test_counts_are_met_and_the_route_fits_the_exact_schedule_of_fast_hold(self):
        path = drag.route(self.text)
        counts = [0] * 6
        for x, _ in path[1:]:
            counts[x] += 1
        for col in (0, 1, 5):
            self.assertGreaterEqual(counts[col], 34)
        profile = touch_profile.FAST_HOLD
        ms = route_limit.check_schedule(path, profile, route_limit.DEFAULT_MOVE_TIME_MS)   # raises ValueError when too slow
        self.assertLessEqual(ms, route_limit.limit_ms(route_limit.DEFAULT_MOVE_TIME_MS))

    def test_a_miss_plan_is_refused_by_the_gate(self):
        text = autospin('--touch-route', '--touch-cols=0:34,1:34,2:34,3:34,4:34', '--touch-attackers=0,1,2,3,4,5', '--touch-budget=120')
        self.assertRegex(text, r'TOUCH_RESULT=.* MISS')
        with self.assertRaisesRegex(ValueError, 'MISS'):
            drag.route(text)

    def test_probe_log_is_a_plan_log_too(self):
        text = autospin('--touch-probe=10', '--touch-probe-col=3')
        path = drag.route(text)
        self.assertEqual(len(path) - 1, 10)
        self.assertTrue(all(x == 3 for x, _ in path))
        self.assertIsNotNone(drag.release_rows(text, path))


@unittest.skipUnless(NODE, 'node is needed')
class TwoPhaseGate(unittest.TestCase):
    """Item 7: the two-phase plan (phase 1 farms the column under the target, phase 2 is the solver) is a normal plan log for drag.py."""
    @classmethod
    def setUpClass(cls):
        cls.text = autospin('--touch-two-phase', '--touch-hearts', '0:200,1:200,5:100', '--touch-steps', '120', '--first-combos=3+')

    def test_the_plan_log_is_accepted_by_plan_test_and_the_release_rows_agree(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan = Path(tmp) / 'plan.txt'
            plan.write_text(self.text, encoding='utf-8')
            done = subprocess.run([sys.executable, str(HERE / 'drag.py'), '--plan-test', str(plan)], capture_output=True, text=True, timeout=60)
        self.assertEqual((done.returncode, done.stdout.strip()), (0, 'accept'), done.stdout + done.stderr)
        path = drag.route(self.text)
        rows = drag.release_rows(self.text, path)
        self.assertIsNotNone(rows)
        after = [row.split('=', 1)[1] for row in self.text.splitlines() if row.startswith('[TOS] BOARD_AFTER_ROW')]
        letters = {v: k for k, v in NAMES.items()}
        self.assertEqual(rows, [''.join(letters[c] for c in row.split(',')) for row in after])   # the original board, the whole route: the solver's board of phase 2

    def test_phase_1_is_the_phone_proven_farm_route_and_the_route_fits_the_move_time(self):
        import taps
        path = drag.route(self.text)
        self.assertEqual(path[:3], [(5, 0), (5, 1), (5, 2)])
        counts = [0] * 6
        for x, _ in path[1:35]:
            counts[x] += 1
        self.assertEqual(counts[5], 34)   # 34 steps of phase 1 are all in column 5 (the others are already at the target)
        self.assertLessEqual(len(path) - 1, 120)
        taps.touch_schedule(path, touch_profile.FAST_HOLD)   # raises ValueError when above the move time with the packet margin
        self.assertRegex(self.text, r'TOUCH_RESULT=.* ok')


class Budget(unittest.TestCase):
    def test_numbers_come_from_route_limit(self):
        rows = touch_budget.table(5000, touch_profile.FAST_HOLD)
        fast_hold = next(r for r in rows if r['profile'] == 'fast-hold')
        self.assertEqual(fast_hold['max_moves_worst_case'], route_limit.max_moves(5000, touch_profile.FAST_HOLD))
        self.assertEqual(fast_hold['max_moves_worst_case'], 120)
        self.assertGreater(fast_hold['max_moves_column_run'], fast_hold['max_moves_worst_case'])
        self.assertEqual(fast_hold['limit_ms'], route_limit.limit_ms(5000))
        wifi = next(r for r in rows if r['profile'] == 'wifi-hold')
        self.assertLess(wifi['max_moves_worst_case'], 102, '3 x 34 touches cannot be played with wifi-hold in 5 s')

    def test_column_capacity_is_exact(self):
        import taps
        profile = touch_profile.FAST_HOLD
        n = touch_budget.column_capacity(profile, 5000)
        taps.touch_schedule(touch_budget.column_run(n), profile, 5000)   # the rule of drag.py: planned + 150 ms + 0.85 ms per packet (review round 3, M1)
        with self.assertRaises(ValueError):
            taps.touch_schedule(touch_budget.column_run(n + 1), profile, 5000)
        self.assertGreater(n, 120)   # the phone-proven 120 cells fit

    def test_flags_line_and_plan_check(self):
        import io
        from contextlib import redirect_stdout
        with tempfile.TemporaryDirectory() as tmp:
            plan = Path(tmp) / 'plan.txt'
            plan.write_text('[TOS] PATH=0,0 0,1 0,2\n[TOS] DRY_RUN=1\n')
            out = io.StringIO()
            with redirect_stdout(out):
                code = touch_budget.main(['--profile', 'fast-hold', '--plan', str(plan)])
        self.assertEqual(code, 0)
        self.assertIn('TOUCH_BUDGET_FLAGS=--touch-budget=120 --touch-budget-source=', out.getvalue())
        self.assertTrue(json.loads(out.getvalue().strip().splitlines()[-1])['fits'])

    def test_a_route_over_the_limit_exits_2(self):
        import io
        from contextlib import redirect_stdout
        with tempfile.TemporaryDirectory() as tmp:
            plan = Path(tmp) / 'plan.txt'
            plan.write_text('[TOS] PATH=' + ' '.join(f'{x},{y}' for x, y in touch_budget.column_run(300)) + '\n[TOS] DRY_RUN=1\n')
            with redirect_stdout(io.StringIO()):
                code = touch_budget.main(['--profile', 'fast-hold', '--plan', str(plan)])
        self.assertEqual(code, 2)


if __name__ == '__main__':
    unittest.main()
