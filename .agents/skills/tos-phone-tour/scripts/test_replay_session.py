"""Work order 65, point 5 (tier slow): the replay rig itself must not rot. Two short recorded sessions are replayed through today's
tools against the fake phone: one weapon stage (arena-task/run10: two turns) and the first turns of one arena battle (arena-1209: an
accepted turn with a user answer, the killing turn whose live drag ended exit 3, a hand-sent puzzle drag), and turn.py with an arena
plan over the first two defenders of that battle. Recorded data comes from the main folder (TOS_SHOTS, TOS_CELLS_DATA, TOS_REVIEW; a
builder worktree reads the main folder by itself); the tests are skipped when it is absent. The solver and the OCR model run for
real, so nothing here asserts a time: only verdicts, outcomes and facts of the plan."""
import os
from pathlib import Path
import unittest
from unittest.mock import patch

import replay_session as rs

_ENVIRONMENT = dict(os.environ)   # review 65 L4: use_main_folder_data sets TOS_* variables; the module gives them back
rs.use_main_folder_data()
SHOTS = rs.data_root()
WEAPON = SHOTS / 'arena-task' / 'run10'
ARENA = SHOTS / 'arena-1209'


def tearDownModule():
    os.environ.clear()
    os.environ.update(_ENVIRONMENT)


def rows_of(session, names):
    by_name = {r.name: r for r in rs.run_spin(session, only=set(names), out=lambda line: None)}
    return by_name


@unittest.skipUnless((WEAPON / 'actions.log').is_file() and (WEAPON / 'e1.ref.raw').is_file(), 'recorded session arena-task/run10 not found (set TOS_SHOTS)')
class WeaponStage(unittest.TestCase):
    def test_both_turns_play_through_today_s_pipeline(self):
        rows = rows_of('arena-task/run10', ['e1', 'e2'])
        self.assertEqual(set(rows), {'e1', 'e2'})
        e1, e2 = rows['e1'], rows['e2']
        self.assertEqual((e1.live, e1.now, e1.verdict), ('played', 'played', rs.SAME), e1.line())
        self.assertIn('touch', e1.line())
        self.assertNotIn(rs.WORSE, (e1.verdict, e2.verdict), e2.line())
        # e2 was refused live (the cell gate) and sent by hand; the replay shows what today's gate says about the same frame
        self.assertEqual(e2.live, 'refused')
        self.assertEqual(e2.verdict, rs.BETTER, e2.line())


@unittest.skipUnless((ARENA / 'actions.log').is_file() and (ARENA / 't2.ref.raw').is_file(), 'recorded session arena-1209 not found (set TOS_SHOTS)')
class ArenaBattle(unittest.TestCase):
    def test_turns_of_the_first_battle(self):
        rows = rows_of('arena-1209', ['t2', 't5', 't6', 'b1w3'])
        self.assertEqual(set(rows), {'t2', 't5', 't6', 'b1w3'})
        for row in rows.values():
            self.assertNotEqual(row.verdict, rs.WORSE, row.line())
            self.assertNotEqual(row.verdict, rs.CANNOT, row.line())
        self.assertEqual((rows['t2'].live, rows['t2'].now), ('played', 'played'))
        self.assertIn('rule', rows['t5'].line())                                    # a user answer opens the cell gate (rule b)
        self.assertEqual((rows['t6'].live, rows['t6'].now, rows['t6'].verdict), ('uncertain', 'played', rs.BETTER), rows['t6'].line())
        self.assertIn('route same', rows['t6'].line())
        self.assertEqual((rows['b1w3'].kind, rows['b1w3'].now), ('drag', 'played'))

    def test_the_rig_says_worse_when_the_answer_store_is_lost(self):
        """Mutation check (review 65 L4): t5 was played live by rule b (a saved user answer). With an empty answer store the same frame is
        refused, and the table must say WORSE. Without this case the rig could pass everything."""
        import tempfile
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as empty, patch.dict(os.environ, {'TOS_REVIEW': empty}):
            row = rows_of('arena-1209', ['t5'])['t5']
        self.assertEqual((row.live, row.now, row.verdict), ('played', 'refused', rs.WORSE), row.line())
        self.assertIn('unknown_or_special_cell', row.line())

    def test_a_plan_beyond_the_work_budget_is_never_better_and_one_inside_it_is(self):
        """Review 65 round 2 H1 and round 3 M2. The replay solves with a fixed work budget (1 M states, no time cap): the same on every run of
        ONE machine. Before work order 134 the solver sharded its beam over (cores - 1) workers, so the exact state counts, the plans and the number of
        with-more-work rows changed with the core count (now the split is 15 everywhere): this test asserts verdict classes only. x7 (dry run, live: no route) needs more
        than 1 M states on the 16-core development PC: it must be `with-more-work` or (on a machine where even the full run fails) `same`,
        never `better`. q7 needs about 0.43 M states there: `better`."""
        rows = rows_of('arena-1209', ['x7', 'q7'])
        x7, q7 = rows['x7'], rows['q7']
        self.assertNotEqual(x7.verdict, rs.BETTER, x7.line())
        self.assertIn(x7.verdict, (rs.LATER, rs.SAME), x7.line())
        self.assertIn('solver states=', x7.line())
        if x7.verdict == rs.LATER:
            self.assertIn('--search-ms=0', x7.line())
        else:
            self.assertIn('also found no plan', x7.line())
        self.assertEqual((q7.now, q7.verdict), ('dry-ok', rs.BETTER), q7.line())
        self.assertIn('was refused live [solver: ABORT=first-combos', q7.line())
        self.assertIsNotNone(q7.workers)

    def test_turn_py_plays_the_first_defenders_with_an_arena_plan_and_stops_at_the_puzzle_wave(self):
        import tempfile
        import turn_replay
        folder = rs.resolve('arena-1209')
        turns = rs.parse_actions(folder)
        battle = turn_replay.split_battles(folder, turns)[0]
        moves = turn_replay.moves_of(folder, battle)
        self.assertGreaterEqual(len(moves), 3)
        first_three = battle[:battle.index(next(t for t in battle if t.name == 'b1w3')) + 1]   # t1..t3 and the hand-sent puzzle wave
        with tempfile.TemporaryDirectory() as work:
            ctx = rs.make_context('arena-1209', work)
            rows = turn_replay.play_battle('arena-1209', folder, 1, first_three, ctx)
        self.assertTrue(rows)
        self.assertNotIn(rs.WORSE, [r.verdict for r in rows], [r.line() for r in rows])
        text = '\n'.join(r.line() for r in rows)
        self.assertIn('plan_handoff', text)                                        # the puzzle wave is on agent: the loop stops there

    def test_turn_py_plays_the_last_two_defenders_and_ends_the_battle(self):
        """Work order 68: arena-1209 t5 (defender 4) and t6 (defender 5, the killing move): the arrows of the HP strip, the dimmed attack
        animation and the next defender are no stop, and the VICTORY banner after the last kill ends the run with exit 0 (`battle_ended`)."""
        import tempfile
        import turn_replay
        folder = rs.resolve('arena-1209')
        battle = [t for t in turn_replay.split_battles(folder, rs.parse_actions(folder))[0] if t.name in ('t5', 't6')]
        self.assertEqual([t.name for t in battle], ['t5', 't6'])
        # Work order 114: t5 is the gold-cross wave (全消光盾 by the user's word of 12-13). The icon is a stop now (light_cross: 毛倡妓 shows the same picture), but this test is about the
        # end of the battle (the HP arrows, the dimmed attack, the banner), not about the icon: the reading of before the work order is put back for this replay.
        import defender
        real_read = defender.read

        def old_cross(frame):
            r = real_read(frame)
            return defender.Reading('clear_all', 'l', ['--clear-all=l'], r.score, r.rival, r.template) if r.kind == 'light_cross' else r

        with tempfile.TemporaryDirectory() as work, patch.object(defender, 'read', side_effect=old_cross):
            rows = turn_replay.play_battle('arena-1209', folder, 1, battle, rs.make_context('arena-1209', work))
        self.assertEqual(len(rows), 1, [r.line() for r in rows])
        row = rows[0]
        self.assertEqual((row.now, row.verdict), ('sent 2', rs.SAME), row.line())
        self.assertIn('stop: battle_ended', row.line())
        self.assertIn('WAVE 2/5 battle ended moves=1', row.line())   # review 68 L5: the plan's wave is 2 of 5 in this two-move subset


if __name__ == '__main__':
    unittest.main()
