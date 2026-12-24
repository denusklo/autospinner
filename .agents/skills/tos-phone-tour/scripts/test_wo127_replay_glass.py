"""Work order 127: the labelled shocked series through the shocked path of the fast loop, the picture test for more than 6 animated cells, the shock look limits on the recorded Dark runes, and
the glass GO/END references of issue #79 through spin.sh (replay127.py). Needs the recordings of the main folder (phone/screenshots, local): without them every test skips (5 tests)."""
import unittest

import replay127

CASES = {c.name: c for c in replay127.cases()} if replay127.SHOTS is not None else {}
recorded = unittest.skipUnless(CASES, 'the recordings of the main folder are not on this machine')


def run(name):
    replay127.replay108.use_main_store()
    return replay127.run_case(CASES[name])


@recorded
class Series(unittest.TestCase):
    def test_the_series_path_of_the_loop(self):
        got = run('series a_wood path of the loop without the screen check (8 captures, 2 shocked)')
        self.assertEqual((got.kind, got.wrong), ('planned', []), got.text)
        got = run('series a_fire path of the loop without the screen check (8 captures, 7 shocked)')
        self.assertEqual(got.kind, 'STOP')
        self.assertIn('shocked_maybe: 1,2', got.text)

    def test_seven_cells_leave_the_board_comparison_only_with_the_proof_of_the_series(self):
        """The picture test for more than 6 animated cells (issue #12): the 7 shocked Fire runes of free-1218 a_fire."""
        import shock_colour
        import shock_eval
        import special_cells
        frames, truth, _ = shock_eval.labelled_series(replay127.SHOTS)['a_fire']
        shocked = sorted(truth)
        self.assertEqual(len(shocked), 7)
        route = [c for c in ((x, y) for y in range(5) for x in range(6)) if c not in shocked][:2]
        notes = special_cells.shocked_gate(frames[0], route, '', shocked, tuple(frames))
        self.assertTrue(any('shocked cells' in n for n in notes))
        plain = next(c for c in ((x, y) for y in range(5) for x in range(6)) if c not in shocked and shock_colour.look_series(frames).get(c, {}).get('state', 'plain') == 'plain' and c not in route)
        with self.assertRaisesRegex(special_cells.Refused, 'Named as shocked but not recognised as shocked'):
            special_cells.shocked_gate(frames[0], route, '', shocked + [plain], tuple(frames))
        with self.assertRaisesRegex(special_cells.Refused, 'The route enters shocked cell'):
            special_cells.shocked_gate(frames[0], [shocked[0], route[0]], '', shocked, tuple(frames))

    def test_the_shock_look_limits_on_the_recorded_dark_runes(self):
        rows = dict(replay127.dark_rows())
        self.assertIn('13 of 20 single captures pass the white test', rows['all recorded Dark captures'])
        self.assertTrue(all('the series says shocked' in v for k, v in rows.items() if k.startswith('series a_dark')))


@recorded
class Glass(unittest.TestCase):
    """Issue #79: the 7 recorded GO/END references on a glass rune plan, or stop for a true reason."""
    def test_with_the_decision_of_the_wave_the_references_are_planned_and_pass_the_gate(self):
        for name in ('gods-night/b/cd399@12-16T22:56 keep_one', 'yz-1217/w3w@12-17T12:56 keep_one', 'yz-1217/w3x@12-17T12:57 keep_one'):
            got = run(name)
            self.assertEqual((got.kind, got.wrong), ('planned', []), (name, got.text))

    def test_a_rule_that_the_board_cannot_meet_stops_with_the_count_of_every_shield(self):
        got = run(next(n for n in CASES if n.startswith('yz-1217/w3r') and n.endswith('clear_all')))
        self.assertEqual(got.kind, 'STOP')
        self.assertIn('cleared 7 of 12', got.text)   # 12 shields: the GO cell is counted now (11 before)


if __name__ == '__main__':
    unittest.main()
