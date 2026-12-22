"""Work order 110 (issues #10, #9, #40): RECORDED references through the planning side of the tools (replay110.py: spin_one.run against the fake phone, the real reader and solver, the real send path up
to the touch-down packet; no device, no adb).

Needs the recordings of the main folder (read only): skipped without them (all 5 tests of this file; the core tests of the order are test_wo110_planning.py and test_wo110_gate.py and run
everywhere). Slow (4 planned references, about 15 to 40 s each on a busy machine): slow tier, time in test-timings.json.
  1. The references that the tools stopped on at a neighbour of a mark (`unknown_or_special_cell`) or at the colour under GO (`mark_colour_unreadable`) are planned and pass the veto/gate of the real
     send path on the kept capture; the plan names the colours of the typed plan wherever the recorded send has one, and the hue vote of the reference does not disagree anywhere.
  2. What still stops stops for its true reason (the dialog over the board, the shape plate). The glass-shield waves and the colour under GO on the real captures (review 110, round 2): test_wo110_replay_r2.py.
"""
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import replay110

HAVE = bool(replay110.SHOTS) and (replay110.SHOTS / 'gods-night' / 'b').is_dir()


POOLS = {}   # the cases of a run folder, scanned once (the scan of a folder takes 2 to 15 s)


def case(prefix):
    key = 'free' if prefix.startswith('free-') else prefix.rsplit('/', 1)[0]
    if key not in POOLS:
        POOLS[key] = replay110._free_cases() if key == 'free' else replay110.cases(runs={key})
    pool = POOLS[key]
    found = [c for c in pool if c.name.startswith(prefix)]
    assert len(found) == 1, (prefix, [c.name for c in found])
    return found[0]


def run(prefix, options=()):
    import replay108
    replay108.use_main_store()
    return replay110.run_case(case(prefix), options=options)


@unittest.skipUnless(HAVE, 'the recordings of the main folder are not on this machine')
class NeighboursOfTheMarks(unittest.TestCase):
    def check(self, prefix):
        result = run(prefix)
        self.assertEqual(result.kind, 'planned', (prefix, result.text))
        self.assertEqual((result.wrong, result.doubt), ([], []), prefix)

    def test_the_water_rune_and_the_dark_rune_under_the_sparks_of_end_and_the_burst_of_go(self):
        self.check('gods-night/b/m177')
        self.check('gods-night/b/cd355')

    def test_the_light_rune_that_the_reader_flags_as_a_fire_hazard_under_the_sparks(self):
        self.check('yz-1217/w4i')

    def test_the_pale_enhanced_heart_under_go_is_read_from_the_ring_on_the_captures_of_the_set(self):
        self.check('free-1218/b_goend28#1')


@unittest.skipUnless(HAVE, 'the recordings of the main folder are not on this machine')
class WhatStaysAStop(unittest.TestCase):
    def test_the_dialog_over_the_board_is_no_end_mark(self):
        result = run('arena-1214/cmd/c2w3b')
        self.assertEqual((result.kind, result.text), ('STOP', 'go_mark_without_end_mark'))

    def test_the_glass_shields_need_the_decision_of_the_wave_and_the_shape_plate_is_issue_4(self):
        self.assertIn('plan_handoff:shield_decision', run('gods-night/b/cd399').text)
        self.assertIn('ABORT=puzzle_outline', run('sat-1212/relic/b2t1').text)


if __name__ == '__main__':
    unittest.main()
