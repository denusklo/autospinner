"""Work order 127: the recorded sticky and shocked arena moves through the fast loop (turn.main) with the fake phone (replay127.py). Needs the recordings of the main folder
(phone/screenshots, local): without them every test skips (4 tests). The series and the glass GO/END references are in test_wo127_replay_glass.py."""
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

    def test_the_true_name_of_the_defender_with_the_option_plays_the_move_of_waves_read(self):
        """Round 2 (review 127, Medium 1): `--wave N --defender NAME --sticky` (the name is the read of that wave) plays what `--waves-read --sticky` plays. The name without the option: the
        loop stops on this capture at its start inspection (`sticky_look_unnamed`, the table of replay127.py), and the stop of the list by the name alone is a core test (test_wo127.py, StickyDefender)."""
        name = replay127.STICKY_DEFENDER
        replay127.replay108.use_main_store()
        read, got = (replay127.run_turn(CASES[case], states=100000) for case in ('arena-1214/cmd/b4w5 turn --sticky', f'arena-1214/cmd/b4w5 turn --defender {name} --sticky'))   # one search budget for both
        self.assertEqual((got.kind, got.wrong), ('planned', []), got.text)
        self.assertEqual((got.path, got.letters), (read.path, read.letters))
        self.assertFalse({(0, 2), (3, 3)} & set(cells(got.path)))

    def bright(self, name, cell):
        got = run(f'arena-1214/cmd/{name} turn bright capture first')
        self.assertEqual((got.kind, got.wrong), ('planned', []), (name, got.text))
        self.assertNotIn(cell, cells(got.path))

    def test_the_shocked_arena_moves(self):
        """Issue #12: a15b1w3 and a15b2w3 through turn.py. The reference of each send is a dim phase (no move, capture again), the capture before the touch a bright one.
        (Round 2: two tests, so that no shard of this file runs four loops: the second half is test_the_shocked_arena_moves_before_the_touch.)"""
        got = run('arena-1214/cmd/a15b1w3 turn reference (dim phase)')
        self.assertEqual(got.kind, 'STOP')
        self.assertIn('shocked_not_seen: 4,4', got.text)
        self.bright('a15b1w3', (4, 4))

    def test_the_shocked_arena_moves_before_the_touch(self):
        self.bright('a15b2w3', (4, 2))
        got = run('arena-1214/cmd/a15b1w3 turn bright capture, then the dim one')
        self.assertEqual(got.kind, 'veto')
        self.assertIn('shocked_refused:Named as shocked but not recognised as shocked', got.text)


if __name__ == '__main__':
    unittest.main()
