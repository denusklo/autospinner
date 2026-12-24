"""Work order 127: the recorded cases of issues #3, #6, #16 and #79 through spin.sh (spin_one.run) with the fake phone (replay127.py). Needs the recordings of the main folder
(phone/screenshots, local): without them every test skips (7 tests). The gate rows are in test_wo127_replay_gate.py, the loop cases (turn.py) and the series in test_wo127_replay_turn.py."""
import unittest

import replay127

CASES = {c.name: c for c in replay127.cases()} if replay127.SHOTS is not None else {}
recorded = unittest.skipUnless(CASES, 'the recordings of the main folder are not on this machine')


def run(name):
    replay127.replay108.use_main_store()
    return replay127.run_case(CASES[name])


def cells(path):
    return [tuple(map(int, p.split(','))) for p in path.split()]


@recorded
class Sticky(unittest.TestCase):
    def test_the_two_arena_waves_are_planned_with_the_declared_kind_and_the_route_keeps_out(self):
        for name, keep_out in (('b4w5', [(0, 2), (3, 3)]), ('b5w5', [(2, 1), (3, 3)])):
            got = run(f'arena-1214/cmd/{name} spin --sticky')
            self.assertEqual((got.kind, got.wrong), ('planned', []), got.text)   # the touch-down was written: the plan passed the gate on the capture before the touch too
            self.assertFalse(set(keep_out) & set(cells(got.path)), name)

    def test_without_the_declaration_an_arena_wave_stops_by_name(self):
        got = run('arena-1214/cmd/b4w5 spin no option')   # b5w5 stops the same way (the table of replay127.py); one run keeps this file short
        self.assertEqual(got.kind, 'STOP')
        self.assertIn('sticky_look_unnamed:0,2 3,3', got.text)

    def test_the_true_name_of_the_defender_with_the_option_plays_the_move_of_the_option_alone(self):
        """Round 2 (review 127, Medium 1): `--defender NAME --sticky` with the name of the entry `sticky` of the defender list. Before, the name stopped the tool before --sticky could act."""
        name = replay127.STICKY_DEFENDER
        alone = run('arena-1214/cmd/b4w5 spin --sticky')
        got = run(f'arena-1214/cmd/b4w5 spin --defender {name} --sticky')
        self.assertEqual((got.kind, got.wrong), ('planned', []), got.text)
        self.assertEqual((got.path, got.letters), (alone.path, alone.letters))
        self.assertFalse({(0, 2), (3, 3)} & set(cells(got.path)))
        got = run(f'arena-1214/cmd/b4w5 spin --defender {name} no --sticky')   # the name alone: still the stop, before the capture
        self.assertEqual((got.kind, got.path), ('STOP', ''))
        self.assertIn('plan_handoff:defender_list:sticky: the route of this defender is `tool+hand` and the tools play it only with --sticky', got.text)

    def test_the_option_on_a_board_without_a_sticky_rune_stops(self):
        """Round 2 (review 127, Low): a capture that shows no hazy cell is not planned as an ordinary board when --sticky was typed for it."""
        got = run('preset-run/s4/p2b spin --sticky (no sticky rune on the board)')
        self.assertEqual((got.kind, got.path), ('STOP', ''))
        self.assertIn('sticky_declared_not_seen', got.text)

    def test_the_answered_look_of_2026_12_09_needs_no_option_and_an_unread_colour_stops(self):
        got = run('relic-run/w2a spin no option (answered look)')
        self.assertEqual((got.kind, got.wrong), ('planned', []), got.text)
        self.assertFalse({(2, 3), (1, 4)} & set(cells(got.path)))
        got = run('relic-run/w2b spin no option (answered look)')
        self.assertEqual(got.kind, 'STOP')
        self.assertIn('sticky_colour_unreadable:1,4', got.text)


@recorded
class Slash(unittest.TestCase):
    def test_the_slashed_boards_are_planned_and_sent_by_spin_sh(self):
        for name in ('preset-run/s4/p2a spin', 'preset-run/s4/p2b spin'):   # arena-t1/r-u1 (the board of work order 44) is a core test: its board is a fixture
            got = run(name)
            self.assertEqual((got.kind, got.wrong), ('planned', []), (name, got.text))


@recorded
class Lock(unittest.TestCase):
    def test_the_locked_board_is_planned_without_clearing_a_locked_rune(self):
        got = run('arena-t1/v2-now spin (lock glow on every Wood rune)')
        self.assertEqual(got.kind, 'planned', got.text)


if __name__ == '__main__':
    unittest.main()
