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

    def test_battle_5_reads_the_heart_the_four_dot_shield_the_cross_and_the_crest(self):
        rows = self.rows('sat-1212/b5')
        text = '\n'.join(' '.join(r.detail) for r in rows)
        for label in ('five_colour', 'light_cross', 'first_no:d'):   # work order 114: the gold cross is `light_cross` (was clear_all:l); the shield of b5 w2 has FOUR dots; its demand is the superset (work order 86 round 3)
            self.assertIn(label, text)
        self.assertNotIn('DEFENDER LOOSER', text)
        self.assertFalse([r for r in rows if r.verdict == rs.WORSE], [r.line() for r in rows])


@unittest.skipUnless((SHOTS / 'sat-1212' / 'cw7.ref.raw').is_file(), 'the recording sat-1212 is not on this machine (set TOS_SHOTS)')
class StartEndGateIsNotPassed(unittest.TestCase):
    """Review 80 round 1 (H1). The tools READ and PLAN a start/end wave (marks over three captures, the spill of the burst over the neighbours), but the check
    directly before the touch was the old exact one and it refused such a board (work order 108 replaced it for a GO/END board by marked_board.check: see test_wo108_*.py; this test still pins that the exact
    comparison of two captures fails, which is why): the GO burst and the END sparks move in every capture, so the planning capture
    and the gate capture of the same board are never identical. The three moves that the commander sent by hand (drag.py, exit 0) pin this: the route is read right,
    and both tools refused at the gate (work order 80: a strict refusal, not a play). Work order 108 built the gate for a board with a route (marked_board.py)."""
    MOVES = (('cw7', 'drag-gate-1797094458727238700', ((5, 2), (1, 3))), ('cx2', 'drag-gate-1797095032523578900', ((0, 0), (1, 4))),
             ('cy1', 'drag-gate-1797096512675598700', ((2, 1), (4, 0))))

    def frames(self, ref, gate):
        import drag
        folder = SHOTS / 'sat-1212'
        return drag.raw_frame((folder / f'{ref}.ref.raw').read_bytes()), drag.raw_frame((folder / f'{gate}.raw').read_bytes())

    def test_the_route_is_read_from_the_planning_capture_and_the_gate_capture_together(self):
        import turn
        for ref, gate, route in self.MOVES:
            planning, live = self.frames(ref, gate)
            self.assertEqual(turn.mark_info(planning, more=lambda: [live, live])['route'], route, ref)

    def test_the_board_of_the_gate_capture_is_never_the_board_of_the_planning_capture(self):
        import numpy as np
        import drag
        for ref, gate, route in self.MOVES:
            planning, live = self.frames(ref, gate)
            # spin_one.veto and the veto of turn.py (`board_did_not_settle`) are exactly this comparison: no touch
            self.assertFalse(np.array_equal(drag.board(planning), drag.board(live)), ref)
            self.assertGreater(int((drag.board(planning) != drag.board(live)).any(2).sum()), 5000, ref)   # not a few pixels: 12,000 to 15,000 on these boards


if __name__ == '__main__':
    unittest.main()
