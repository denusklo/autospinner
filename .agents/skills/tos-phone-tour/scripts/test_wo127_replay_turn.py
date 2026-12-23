"""Work order 127: the recorded sticky and shocked arena moves through the fast loop (turn.main) with the fake phone (replay127.py). Needs the recordings of the main folder
(phone/screenshots, local): without them every test skips (2 tests). The series and the glass GO/END references are in test_wo127_replay_glass.py."""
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
class Loop(unittest.TestCase):
    def test_a_sticky_arena_wave_is_played_with_the_icon_and_the_option(self):
        got = run('arena-1214/cmd/b4w5 turn --sticky')
        self.assertEqual((got.kind, got.wrong), ('planned', []), got.text)
        self.assertFalse({(0, 2), (3, 3)} & set(cells(got.path)))

    def test_the_shocked_arena_moves(self):
        """Issue #12: a15b1w3 and a15b2w3 through turn.py. The reference of each send is a dim phase (no move, capture again), the capture before the touch a bright one."""
        got = run('arena-1214/cmd/a15b1w3 turn reference (dim phase)')
        self.assertEqual(got.kind, 'STOP')
        self.assertIn('shocked_not_seen: 4,4', got.text)
        for name, cell in (('a15b1w3', (4, 4)), ('a15b2w3', (4, 2))):
            got = run(f'arena-1214/cmd/{name} turn bright capture first')
            self.assertEqual((got.kind, got.wrong), ('planned', []), (name, got.text))
            self.assertNotIn(cell, cells(got.path))
        got = run('arena-1214/cmd/a15b1w3 turn bright capture, then the dim one')
        self.assertEqual(got.kind, 'veto')
        self.assertIn('shocked_refused:Named as shocked but not recognised as shocked', got.text)


if __name__ == '__main__':
    unittest.main()
