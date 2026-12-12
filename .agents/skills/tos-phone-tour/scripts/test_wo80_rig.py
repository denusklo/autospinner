"""Work order 80, point 7: the replay rig on the arena of 2026-12-12/13 (sat-1212/b1 .. b5, one folder per battle). The recordings are read from the main folder
(read only); without them the test is skipped. Slow: one battle takes about 25 s."""
import os
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / 'phone/tools'))
import replay_session as rs
import turn_replay

rs.use_main_folder_data()
SHOTS = Path(os.environ.get('TOS_SHOTS') or ROOT / 'phone/screenshots')


@unittest.skipUnless((SHOTS / 'sat-1212' / 'b3' / 'actions.log').is_file(), 'the recording sat-1212 is not on this machine (set TOS_SHOTS)')
class SatBattles(unittest.TestCase):
    def rows(self, session):
        """The rows of turn.py on the recorded battle of the session folder (the saved live loops are not replayed here)."""
        import tempfile
        folder = rs.resolve(session)
        battles = turn_replay.split_battles(folder, rs.parse_actions(folder))
        out = []
        with tempfile.TemporaryDirectory() as work:
            ctx = rs.make_context(session, work)
            for number, battle in enumerate(battles, 1):
                out += turn_replay.play_battle(session, folder, number, battle, ctx)
        return out

    def test_the_five_battles_are_sessions_of_the_rig(self):
        for number in range(1, 6):
            self.assertIn(f'sat-1212/b{number}', rs.SESSIONS)
            self.assertIn('sat-1212', turn_replay.ARENA_SESSIONS)

    def test_battle_3_turn_py_plays_the_waves_it_reads_and_never_with_less_than_the_live_operator_asked_for(self):
        """Side mark `>=6 COM`, a counter burst, a flame plate: before work order 80 turn.py stopped at the first planning step of every wave of this battle (unknown icon)."""
        rows = self.rows('sat-1212/b3')
        self.assertEqual(sum(int(r.now.split()[1]) for r in rows if r.now.startswith('sent ')), 4, [r.line() for r in rows])   # W1, W4 (2 moves), W5
        text = '\n'.join(r.line() + ' '.join(r.detail) for r in rows)
        self.assertNotIn('DEFENDER LOOSER', text)
        self.assertNotIn('CONSTRAINT BROKEN', text)
        self.assertIn('accumulate:f+combo_floor:6@side', text)
        self.assertIn('clear_all:f+combo_floor:6@side', text)
        self.assertFalse([r for r in rows if r.verdict == rs.WORSE], [r.line() for r in rows])

    def test_battle_5_reads_the_heart_the_five_colour_shield_the_cross_and_the_crest(self):
        rows = self.rows('sat-1212/b5')
        text = '\n'.join(' '.join(r.detail) for r in rows)
        for label in ('five_colour', 'clear_all:l', 'first_no:d'):
            self.assertIn(label, text)
        self.assertNotIn('DEFENDER LOOSER', text)
        self.assertFalse([r for r in rows if r.verdict == rs.WORSE], [r.line() for r in rows])


if __name__ == '__main__':
    unittest.main()
