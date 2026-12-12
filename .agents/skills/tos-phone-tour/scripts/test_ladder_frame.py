"""Work order 59: the saved arena frame fa5.ref.raw (battle 5 wave 4, 2026-12-09) reaches 5+ without extra flags.

Slow tier (real node solver, 15 s). Needs TOS_SHOTS=<main folder>/phone/screenshots; without the frame the tests are skipped.
The limit numbers and flags are in test_ladder.py; the solver ladder itself is in phone/test-ladder.js.
"""
import os
from pathlib import Path
from unittest.mock import patch
import subprocess
import unittest

import drag
import route_limit as rl
import subprocess_cache
import touch_profile as tp
import turn

# Work order 78: the node solver calls are cached (subprocess_cache.py; keyed on the arguments, the frame and every solver file; FREEZE_CACHE=strict in run-tests.js).
subprocess_cache.install(cache_file=Path(__file__).resolve().parent/'fixtures/ladder-frame-subprocess-cache.json')

SHOTS = Path(os.environ.get('TOS_SHOTS') or turn.PHONE/'screenshots')
FA5 = SHOTS/'arena-1209/fa5.ref.raw'


@unittest.skipUnless(FA5.is_file(), 'needs the saved arena frame fa5.ref.raw (set TOS_SHOTS to the main screenshots folder)')
class SavedFrame(unittest.TestCase):
    """Arena battle 5 wave 4 (2026-12-09): the default search said routing-failed for --clear-all=f --first-combos=5+."""

    def solve(self, *flags):
        frame = drag.raw_frame(FA5.read_bytes())
        proc = subprocess.run(['node', str(turn.PHONE/'autospin.js'), '--spin-frame', '--dry', '--raw-board-log', *flags],
                              input=turn.frame_input(frame), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=170)
        return proc.returncode, proc.stdout.decode('utf-8')

    def test_five_plus_without_extra_flags(self):
        code, text = self.solve('--clear-all=f', '--first-combos=5+', '--search-ms=0')
        self.assertEqual(code, 0, text)
        self.assertIn('ESCALATE', text)
        self.assertIn('CLEAR_ALL=Fire:4/4 ok', text)
        path, labels = turn.parse_plan(code, text, 5)         # the guard of turn.py: at least 5 total combos, a real route
        self.assertGreater(len(path) - 1, rl.max_moves(5000, tp.CONSERVATIVE))                  # the 5+ route is longer than a conservative drag allows

    def test_conservative_limit_gives_no_five_plus_and_says_so(self):
        code, text = self.solve('--clear-all=f', '--first-combos=5+', '--max-moves=%d' % rl.max_moves(5000, tp.CONSERVATIVE),
                                '--search-ms=0', '--search-states=1200000')
        self.assertIn('NOT_FOUND after ladder to beam=', text)
        self.assertRegex(text, r'\((work budget used|all rungs ran, budget left)\); route limit \d+ moves from --max-moves')
        with self.assertRaises(turn.Stop) as stop:
            turn.parse_plan(code, text)
        self.assertIn('ABORT', str(stop.exception))           # turn.py refuses: it never plays a floor it did not reach

    def test_fast_hold_limit_reaches_five_plus(self):
        code, text = self.solve('--clear-all=f', '--first-combos=5+', '--max-moves=%d' % rl.max_moves(5000, tp.FAST_HOLD),
                                '--search-ms=0')
        path, labels = turn.parse_plan(code, text, 5)
        self.assertLessEqual(len(path) - 1, rl.max_moves(5000, tp.FAST_HOLD))


    def test_usb_device_without_a_profile_variable_gets_the_fast_hold_limit_and_five_plus(self):
        # Review round 1 (High): with work order 58 a USB drag runs at fast-hold without TOS_DRAG_PROFILE. The route limit must
        # follow, else the default flow gives NOT_FOUND on this frame again. touch_profile.choose is patched like work order 58's.
        env = {k: v for k, v in os.environ.items() if k != 'TOS_DRAG_PROFILE'}
        with patch.dict(os.environ, env, clear=True), patch.object(tp, 'choose', lambda serial: tp.FAST_HOLD, create=True):
            limit = rl.max_moves(None, rl.profile_for('ABC123'))
        self.assertEqual(limit, 120)
        code, text = self.solve('--clear-all=f', '--first-combos=5+', '--max-moves=%d' % limit, '--search-ms=0')
        path, labels = turn.parse_plan(code, text, 5)
        self.assertGreater(len(path) - 1, rl.max_moves(5000, tp.CONSERVATIVE))
        rl.check_schedule(path, tp.FAST_HOLD, 5000)            # and the exact schedule of that 51-move route fits 5 s

    def test_combo_policy_through_the_frame_reads_stdin_once_and_gives_a_plan_that_turn_py_accepts(self):
        # Work order 70: --combo-policy=auto solves the same frame several times (it reads stdin once); the plan of the chosen step is printed
        # alone, DRY_RUN last, so that turn.parse_plan accepts it. On this board (clear-all Fire, battle 5 wave 4) 5+ exists only above 23 cells.
        limit = rl.max_moves(5000, tp.FAST_HOLD)
        code, text = self.solve('--clear-all=f', '--combo-policy=auto', '--max-moves=%d' % limit, '--search-ms=0', '--search-states=800000', '--min-total-combos=5')
        self.assertEqual(code, 0, text)
        policy = [l for l in text.splitlines() if l.startswith('[TOS] POLICY')]
        self.assertTrue(policy[0].startswith('[TOS] POLICY auto kind=clear-all start=base '), policy[0])
        self.assertTrue(any(' chosen step ' in l for l in policy), policy)
        path, labels = turn.parse_plan(code, text, 5)             # the plan floor 5 holds: nothing below it is played
        self.assertGreater(len(path) - 1, rl.max_moves(5000, tp.CONSERVATIVE))
        rl.check_schedule(path, tp.FAST_HOLD, 5000)
        self.assertEqual(sum(1 for l in text.splitlines() if l.startswith('[TOS] SOLVE ')), 1)   # one plan, the chosen one
        # the same frame with a typed floor: the policy is off and the old output stands
        code, text = self.solve('--clear-all=f', '--first-combos=5+', '--combo-policy=auto', '--max-moves=%d' % limit, '--search-ms=0')
        self.assertIn('[TOS] POLICY off: --first-combos=5+ pins the search', text)
        turn.parse_plan(code, text, 5)


if __name__ == '__main__':
    unittest.main()
