"""Work order 128 (issue #78): what the tools say and show about the WIDE combo search of the solver (work order 112). No phone, no network, no solver, no recordings.

  - spin.sh shows the WIDE_ lines (the pattern of its grep is read from the file and used on a real log);
  - replay_session.plan_facts reads WIDE_WORK; a result that the time cap cut inside a wide rung is cannot-replay (unstable), and a work budget that ended a wide rung
    counts as the budget of the row (the second run with the full budget);
  - turn_replay marks a row the same way from the plan logs that turn.py wrote;
  - the help texts name the live flags, the wall time and the flag that is not wired.
The three logs are the lines of real solver runs on phone/fixtures/combo8/w6a.txt (`--total-combos=8+ --max-moves=32`): CUT_TIME with `--search-ms=6000`, CUT_STATES with the
replay's options (`--search-ms=0 --search-states=1000000`), FOUND with the default caps."""
from pathlib import Path
import re
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import replay_session as rs
import turn_replay as tr

HERE = Path(__file__).resolve().parent
ABORT = '[TOS] ABORT=total-combos combos=7 required>=8 (no touch sent; the escalation ladder already ran: see NOT_FOUND above)\n'
CUT_TIME = ('[TOS] LADDER_WORK states=317739 of 4000000 ms=5581 result=not-found\n'
            '[TOS] WIDE_RUNG beam=6000 maxPath=32 result=short first=5 combos=5 moves=9 states=26956\n'
            '[TOS] WIDE_WORK states=26956 of 4000000 ms=550 stopped_by=time result=not-found\n'
            '[TOS] NOT_FOUND after ladder and wide rungs to beam=6000 maxPath=32 (time cap used, 1 of 2 wide rungs ran)\n' + ABORT)
CUT_STATES = ('[TOS] LADDER_WORK states=317739 of 1000000 ms=5379 result=not-found\n'
              '[TOS] WIDE_RUNG beam=6000 maxPath=32 result=short first=7 combos=7 moves=16 states=377271\n'
              '[TOS] WIDE_RUNG beam=20000 maxPath=32 result=short first=5 combos=6 moves=12 states=317396\n'
              '[TOS] WIDE_WORK states=694667 of 1000000 ms=5705 stopped_by=states result=not-found\n'
              '[TOS] NOT_FOUND after ladder and wide rungs to beam=20000 maxPath=32 (work budget used)\n' + ABORT)
FOUND = ('[TOS] LADDER_WORK states=317739 of 4000000 ms=5604 result=not-found\n'
         '[TOS] WIDE_RUNG beam=6000 maxPath=32 result=short first=7 combos=7 moves=16 states=377271\n'
         '[TOS] WIDE_RUNG beam=20000 maxPath=32 result=met first=7 combos=8 moves=24 states=974702\n'
         '[TOS] WIDE_WORK states=1351973 of 4000000 ms=7725 result=found\n')


class SpinShows(unittest.TestCase):
    def test_the_grep_of_spin_sh_shows_the_wide_lines_and_what_it_showed_before(self):
        lines = [l for l in (HERE / 'spin.sh').read_text(encoding='utf-8').splitlines() if l.startswith("grep -E '") and '$name.log' in l]
        self.assertEqual(len(lines), 1)
        pattern = re.match(r"grep -E '([^']+)'", lines[0])[1]
        self.assertEqual(pattern.split('|'), ['POLICY ', 'SOLVE ms', 'ABORT=', 'MAX_MOVES=', 'ESCALATE ', 'LADDER_WORK', 'WIDE_', 'TOTAL_RUNG', 'TOTAL_WORK', 'NOT_FOUND'])
        for log in (CUT_TIME, CUT_STATES, FOUND):
            self.assertEqual([l for l in log.splitlines() if re.search(pattern, l)], log.splitlines())
        self.assertIsNone(re.search(pattern, '[TOS] BOARD_ROW0=Fire,Water,Fire,Fire,Wood,Wood'))


class PlanFacts(unittest.TestCase):
    def test_the_time_cap_is_read_from_both_work_lines(self):
        self.assertEqual(rs.plan_facts(CUT_TIME)['cut_by_time'], ['WIDE_WORK'])
        self.assertTrue(rs.plan_facts(CUT_TIME)['stopped_by_time'])
        ladder = CUT_TIME.replace('ms=5581 result', 'ms=8001 stopped_by=time result').replace('ms=550 stopped_by=time', 'ms=550')
        self.assertEqual(rs.plan_facts(ladder)['cut_by_time'], ['LADDER_WORK'])
        for log in (CUT_STATES, FOUND, ''):
            self.assertFalse(rs.plan_facts(log)['stopped_by_time'], log)
            self.assertEqual(rs.plan_facts(log)['cut_by_time'], [])
        note = rs.unstable_note(['WIDE_WORK'])
        self.assertIn('unstable', note)
        self.assertIn('WIDE_WORK stopped_by=time', note)
        self.assertNotIn('LADDER_WORK', note)
        self.assertEqual(rs.unstable_note(['LADDER_WORK']),
                         'unstable: the solver stopped at its time cap (LADDER_WORK stopped_by=time); the result depends on the machine')   # the text of before

    def test_the_time_limit_of_the_l_groups_and_of_the_shape_is_read_too(self):
        """Issue #155, L6: the lines of phone/mech-mode.js and phone/shape-mode.js. A replay of such a move can show another plan, and then the row says why."""
        for name, cut in (('L_GROUPS_WORK', 'the search for more combos'), ('SHAPE_WORK', 'the search')):
            line = f'[TOS] {name} states=900 of 6000000 ms=9990 stopped_by=time (the time limit of 10000 ms from the start of the program cut {cut}: another run can find another plan)'
            self.assertEqual(rs.plan_facts(line + chr(10))['cut_by_time'], [name])
            self.assertIn(f'{name} stopped_by=time', rs.unstable_note([name]))
            for end in ('stopped_by=states', 'finished=all_rungs'):
                self.assertEqual(rs.plan_facts(f'[TOS] {name} states=900 of 6000000 ms=9990 {end} (the same plan on every machine)' + chr(10))['cut_by_time'], [])

    def test_the_work_of_the_wide_rungs_adds_to_the_ladder(self):
        self.assertEqual(rs.search_work(rs.plan_facts(CUT_STATES)), dict(states=317739 + 694667, budget=1000000, ms=5379 + 5705, stopped_by='states'))
        self.assertEqual(rs.search_work(rs.plan_facts(FOUND))['stopped_by'], None)
        ladder_only = rs.plan_facts('[TOS] LADDER_WORK states=9 of 10 ms=5 stopped_by=states result=not-found\n')
        self.assertEqual(rs.search_work(ladder_only), ladder_only['ladder'])
        self.assertIsNone(rs.search_work(rs.plan_facts('')))


class SpinRow(unittest.TestCase):
    """replay_turn with the pipeline replaced by a recorded log: the verdict of the row."""

    def row(self, *results):
        calls = []

        def pipeline(t, folder, ctx, profile, states=rs.WORK_STATES):
            calls.append(states)
            code, log = results[len(calls) - 1]
            return code, 'ABORT=total-combos' if code else '', SimpleNamespace(drags=[], extra=[], transport='usb'), None, [], log, log
        with tempfile.TemporaryDirectory() as folder, patch.object(rs, 'run_pipeline', pipeline):
            turn = rs.Turn(name='w6a', kind='spin', live_exit=1, plan='w6a.log', ref='w6a.ref.raw', options=['--total-combos=8+'])
            return rs.replay_turn(turn, Path(folder), [turn], 0, dict(session='s')), calls

    def test_a_result_that_the_time_cap_cut_in_a_wide_rung_is_unstable(self):
        row, calls = self.row((1, CUT_TIME))
        self.assertEqual(row.verdict, rs.CANNOT)
        self.assertTrue(any('unstable' in d and 'WIDE_WORK stopped_by=time' in d for d in row.detail), row.detail)
        self.assertEqual(calls, [rs.WORK_STATES])

    def test_a_budget_that_ended_in_a_wide_rung_gets_the_second_run_with_the_full_budget(self):
        row, calls = self.row((1, CUT_STATES), (1, CUT_STATES.replace('1000000', '4000000').replace('stopped_by=states ', '')))
        self.assertEqual(calls, [rs.WORK_STATES, None])
        self.assertTrue(any('the full run (default budget of 4000000 states' in d for d in row.detail), row.detail)
        self.assertTrue(any('with the wide rungs' in d for d in row.detail), row.detail)

    def test_the_note_about_more_work_names_the_cap_of_the_search_that_found_the_plan(self):
        """Issue #78: the wide rungs have 5 s more than the ladder, and the note named the 8 s of the ladder for both."""
        source = (HERE.parents[3] / 'phone' / 'autospin.js').read_text(encoding='utf-8')
        ladder, extra = (int(re.search(rf'^const {name} = (\d+);', source, re.M)[1]) // 1000 for name in ('DEFAULT_SEARCH_MS', 'WIDE_EXTRA_MS'))
        for log, cap in ((FOUND, f'{ladder + extra} s cap ({ladder} s of the ladder and {extra} s of the wide rungs)'), (FOUND[:FOUND.index('\n')].replace('not-found', 'found'), f'{ladder} s cap')):
            row, calls = self.row((1, CUT_STATES), (0, log + '\n[TOS] SOLVE first=7 combos=8 moves=1\n[TOS] PATH=0,0 1,0\n'))
            self.assertEqual((row.verdict, calls), (rs.LATER, [rs.WORK_STATES, None]), row.detail)
            note, = [d for d in row.detail if d.startswith('found only with more work')]
            self.assertTrue(note.startswith(f'found only with more work than the live tool does in its {cap}: '), note)

    def test_a_search_that_ended_by_itself_stays_a_plain_refusal(self):
        row, calls = self.row((1, CUT_STATES.replace('stopped_by=states ', '')))
        self.assertEqual(calls, [rs.WORK_STATES])
        self.assertEqual(row.verdict, rs.SAME)          # refused live, refused today
        self.assertFalse(any('unstable' in d for d in row.detail))


class TurnRow(unittest.TestCase):
    def work(self, *logs):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        loop = Path(temp.name) / 'turn-loop-x'
        loop.mkdir()
        for n, text in enumerate(logs, 1):
            (loop / f'turn-{n:03}.log').write_text(text, encoding='utf-8')
        return Path(temp.name)

    def test_a_cut_wide_rung_marks_the_row_and_names_the_log(self):
        row = rs.Row('s', 'battle1:W2', 'turn', 'played', 'sent 2', rs.SAME)
        self.assertTrue(tr.mark_unstable(row, self.work(FOUND, CUT_TIME)))
        self.assertEqual(row.verdict, rs.CANNOT)
        self.assertEqual(len(row.detail), 1)
        self.assertTrue(row.detail[0].startswith('turn-002.log: unstable'), row.detail)

    def test_a_worse_row_keeps_its_verdict_and_gets_the_note(self):
        row = rs.Row('s', 'battle1:W2', 'turn', 'played', 'sent 1', rs.WORSE, ['CONSTRAINT BROKEN: x'])
        self.assertTrue(tr.mark_unstable(row, self.work(CUT_TIME)))
        self.assertEqual((row.verdict, len(row.detail)), (rs.WORSE, 2))

    def test_no_time_cut_changes_nothing(self):
        row = rs.Row('s', 'battle1:W2', 'turn', 'played', 'sent 1', rs.STOP)
        self.assertFalse(tr.mark_unstable(row, self.work(FOUND, CUT_STATES)))
        self.assertEqual((row.verdict, row.detail), (rs.STOP, []))

    def test_both_row_makers_ask_for_the_mark(self):
        for function in (tr.play_battle, tr.live_loops):
            self.assertIn('mark_unstable', function.__code__.co_names, function.__name__)

    def test_the_work_budget_that_ended_a_wide_rung_is_not_a_proof(self):
        self.assertTrue(tr.work_budget_used(self.work(CUT_STATES)))
        self.assertFalse(tr.work_budget_used(self.work(FOUND, CUT_TIME)))


class HelpTexts(unittest.TestCase):
    def test_the_two_help_texts_say_what_is_live_and_what_is_not_wired(self):
        for name in ('spin.txt', 'turn.txt'):
            text = (HERE / 'help' / name).read_text(encoding='utf-8')
            self.assertEqual(text.count('WIDE COMBO SEARCH (work order 112'), 1, name)
            part = text[text.index('WIDE COMBO SEARCH (work order 112'):][:2600]
            for word in ('10 to 13 s', 'WIDE_RUNG', 'WIDE_WORK', 'is NOT wired', "the owner's rule for exact-count shields", 'NOT proven on the phone'):
                self.assertIn(word, part, name)
            self.assertRegex(part, r'--total-combos[ =]N\+')
            self.assertRegex(part, r'--first-combos[ =]N`')

    def test_the_exact_total_is_still_refused_by_the_tools(self):
        line = next(l for l in (HERE / 'spin.sh').read_text(encoding='utf-8').splitlines() if l.strip().startswith('--total-combos)'))
        pattern = re.search(r'pattern="([^"]+)"', line)[1]
        self.assertTrue(re.search(pattern, '8+') and re.search(pattern, 'max'))
        self.assertIsNone(re.search(pattern, '8'))
        import defender_list
        self.assertIsNone(re.fullmatch(defender_list.ALL_FLAGS['total-combos'], '8'))


if __name__ == '__main__':
    unittest.main()
