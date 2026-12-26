"""Work order 105 (issue #73): the planner does not end a route on a shocked rune. Replay-proven on the labelled series of 2026-12-17 and 2026-12-18 (pot-1217, free-1218); NOT phone-proven.

What is tested: (1) `spin_one.shocked_with_series` passes --no-end-cell next to --stop-cell, (2) the dry planner on recorded boards never ends on or touches a shocked cell with it, and does
(control) without it, (3) the second guard `shocked_plan_check` still stops a route that ends on a shocked cell (a route made by hand), (4) spin.sh, the help text and the replay checks
know the option, (5) the operator stop names the option when a floor is missed (turn.parse_plan). The recordings are in the main folder (read only); the replay tests are skipped when they are not there."""
import re
import subprocess as sp
import sys
import unittest
from pathlib import Path

import cv2

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / 'phone/tools'))
import fake_session
import replay_session
import shock_eval
import shock_noend_eval
import spin_one
import turn

SHOTS = shock_eval.shots()
SKIP = unittest.skipIf(SHOTS is None, 'the recordings of 2026-12-17 and 2026-12-18 (pot-1217, free-1218) are not on this machine')
_cache = {}


def data():
    if 'data' not in _cache:
        _cache['data'] = shock_eval.labelled_series(SHOTS)
    return _cache['data']


class SecondGuard(unittest.TestCase):
    """No recordings needed: the stop `plan_shocked_cell` is the second guard and stays."""
    def test_a_hand_made_route_that_ends_on_a_shocked_cell_still_stops_before_any_touch(self):
        labels = ['Water'] * 30
        colours = {(4, 2): 'Light'}
        labels[2 * 6 + 4] = 'Light'
        with self.assertRaises(turn.Stop) as stop:
            spin_one.shocked_plan_check(colours, labels, [(3, 2), (4, 2)])        # the route ENDS on the shocked cell
        self.assertEqual(str(stop.exception), 'plan_shocked_cell:4,2')
        with self.assertRaises(turn.Stop) as stop:
            spin_one.shocked_plan_check(colours, labels, [(4, 2), (4, 3)])        # the route STARTS on it
        self.assertEqual(str(stop.exception), 'plan_shocked_cell:4,2')
        with self.assertRaises(turn.Stop) as stop:
            spin_one.shocked_plan_check(colours, labels, [(3, 2), (4, 2), (4, 3)])  # the route passes through it
        self.assertEqual(str(stop.exception), 'plan_shocked_cell:4,2')
        spin_one.shocked_plan_check(colours, labels, [(3, 2), (3, 3), (4, 3)])      # a route that stays out passes
        labels[2 * 6 + 4] = 'Water'                                                   # the plan plays the cell as another colour: stops as before
        with self.assertRaises(turn.Stop):
            spin_one.shocked_plan_check(colours, labels, [(3, 2), (3, 3)])


class Operator(unittest.TestCase):
    def test_a_stop_that_may_be_the_work_of_the_option_names_it(self):
        said = re.search(r"\[TOS\] NO_END_CELLS=' \+ .*? \+ '([^']+)'\);", (ROOT / 'phone/autospin.js').read_text(encoding='utf-8'))   # the words of the solver behind the cells (review 105 round 2, Low: a line typed here stays right when the solver changes)
        base = f'[TOS] NO_END_CELLS=0,1 4,2{said[1]}\n[TOS] ABORT=first-combos first=3 required=>=5\n'
        with self.assertRaises(turn.Stop) as stop:
            turn.parse_plan(0, base)
        self.assertIn('solver_refused:[TOS] ABORT=first-combos', str(stop.exception))
        self.assertIn('--no-end-cell 0,1 4,2 was on', str(stop.exception))
        with self.assertRaises(turn.Stop) as stop:   # its own reason needs no note; no option, no note
            turn.parse_plan(0, base.replace('first-combos first=3 required=>=5', 'no-end-cell-route no route'))
        self.assertNotIn('was on', str(stop.exception))
        with self.assertRaises(turn.Stop) as stop:
            turn.parse_plan(0, base.split('\n', 1)[1])
        self.assertNotIn('was on', str(stop.exception))

    def test_spin_sh_takes_the_option_and_the_help_says_what_it_does(self):
        sh = (HERE / 'spin.sh').read_text(encoding='utf-8')
        self.assertRegex(sh, r"--no-end-cell\) pattern='\^\[0-5\],\[0-4\]\(\\\+\[0-5\],\[0-4\]\)\{0,29\}\$'")
        self.assertIn('--stop-cell --no-end-cell --enhanced-cell', sh)      # a mechanic target is solved alone
        text = (HERE / 'help/spin.txt').read_text(encoding='utf-8')
        for word in ('--no-end-cell', 'ABORT=no-end-cell-route', 'ABORT=no-end-cell-end', 'plan_shocked_cell', 'NOT proven on the phone', 'work order 105'):
            self.assertIn(word, text)
        self.assertNotIn('A solver flag that forbids the end is not built', text)
        header = (ROOT / 'phone/autospin.js').read_text(encoding='utf-8')
        self.assertIn('--no-end-cell', header.split('*/', 1)[0])
        self.assertRegex((ROOT / 'docs/game/rune-states.md').read_text(encoding='utf-8'), r'Work order 105 \(issue #73\)')

    def test_the_replay_checks_flag_a_route_that_ends_on_a_no_end_cell(self):
        options = ['--no-end-cell=4,2']
        broken, unchecked, evaluated, info = fake_session.needs_check(options, None, [(3, 2), (3, 3), (4, 2)])
        self.assertEqual(broken, ['--no-end-cell=4,2 but the route ends on 4,2'])
        broken, unchecked, evaluated, info = fake_session.needs_check(options, None, [(3, 2), (3, 3), (3, 4)])
        self.assertEqual(broken, [])
        self.assertGreaterEqual(evaluated, 1)
        facts = {'solve': {'moves': '2'}, 'path': [(3, 2), (3, 3), (4, 2)], 'rows': None, 'results': {}, 'cleared': []}
        self.assertIn('--no-end-cell=4,2 but the route ends on 4,2', replay_session.constraints(options, facts))
        facts['path'] = [(3, 2), (3, 3)]
        self.assertFalse([b for b in replay_session.constraints(options, facts) if 'no-end-cell' in b])


@SKIP
class Planner(unittest.TestCase):
    def test_shocked_with_series_adds_no_end_cell_next_to_stop_cell(self):
        frames, truth, source = data()['w2g3']
        options, colours, cells, lines = spin_one.shocked_with_series(['--first-combos=3+'], frames[0], tuple(frames))
        self.assertIn('--stop-cell=3,1+0,2', options)
        self.assertIn('--no-end-cell=3,1+0,2', options)
        self.assertEqual(options[0], '--first-combos=3+')
        self.assertEqual(sum(o.startswith('--no-end-cell=') for o in options), 1)
        again = spin_one.shocked_with_series(['--no-end-cell=5,4', '--stop-cell=5,4'], frames[0], tuple(frames))[0]   # a typed cell is kept, once
        self.assertIn('--no-end-cell=5,4+3,1+0,2', again)
        self.assertIn('--stop-cell=5,4+3,1+0,2', again)
        self.assertEqual(spin_one.shocked_with_series(['--first-combos=3+'], frames[0], ())[0], ['--first-combos=3+'])   # no series: nothing is added

    def test_control_without_the_option_m3_ends_on_a_shocked_cell_with_it_never(self):
        frames, truth, source = data()['m3']
        without = shock_noend_eval.plan(frames[0], truth, ['--first-combos=3+'], False)
        with_ = shock_noend_eval.plan(frames[0], truth, ['--first-combos=3+'], True)
        self.assertTrue(without['plan'] and with_['plan'], (without.get('reason'), with_.get('reason')))
        self.assertTrue(without['ends'])                       # the gap of issue #73: the plan ENDS on a shocked cell
        self.assertEqual(without['route'][-1], (4, 2))
        self.assertFalse(with_['ends'])
        self.assertEqual(with_['through'], [])
        self.assertFalse(set(with_['route']) & set(truth))     # not one shocked cell is entered
        self.assertGreaterEqual(with_['first'], 3)             # the first-batch rule --first-combos=3+ is met
        self.assertIn('--no-end-cell=0,1+4,2', with_['flags'])
        self.assertNotIn('--no-end-cell', ' '.join(without['flags']))

    def test_the_old_plan_is_stopped_by_the_second_guard_and_the_new_plan_passes_it(self):
        frames, truth, source = data()['m3']
        without = shock_noend_eval.plan(frames[0], truth, ['--first-combos=3+'], False)
        with_ = shock_noend_eval.plan(frames[0], truth, ['--first-combos=3+'], True)
        _, labels = turn.parse_plan(0, without['text'])
        with self.assertRaises(turn.Stop) as stop:
            spin_one.shocked_plan_check(truth, labels, without['route'])
        self.assertEqual(str(stop.exception), 'plan_shocked_cell:4,2')
        _, labels = turn.parse_plan(0, with_['text'])
        spin_one.shocked_plan_check(truth, labels, with_['route'])

    def test_every_colour_of_the_labelled_series_stays_out(self):
        for name, options in (('a_water', ['--first-combos=3+']), ('a_dark', ['--first-combos=3+']), ('a_wood', ['--first-combos=3+']), ('a_fire', ['--first-combos=3+']), ('a_light', ['--first-combos=3+'])):
            frames, truth, source = data()[name]
            with_ = shock_noend_eval.plan(shock_noend_eval.usable_frame(frames, truth, 120), truth, options, True)
            self.assertTrue(with_['plan'], (name, with_.get('reason')))
            self.assertFalse(with_['ends'], name)
            self.assertFalse(set(with_['route']) & set(truth), name)


if __name__ == '__main__':
    unittest.main()
