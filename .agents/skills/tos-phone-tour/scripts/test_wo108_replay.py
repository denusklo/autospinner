"""Work order 108 (issues #10, #9, #40): the recorded GO/END sends through the REAL send path (replay108.py) and the veto of the tools on the real pairs (the negative tests on the recorded frames: test_wo108_negative.py).

Needs the recordings of the main folder (phone/screenshots: arena-1214/cmd, arena-1216/b1, gods-night/b, free-1218) and the review store; the whole class is skipped without them (5 test methods here; the
CORE tests of the order are test_wo108_marked_board.py (19) and test_wo108_gate.py (14), which run from the small crops of phone/tools/fixtures/goend-108 and skip nothing).
"One attempt" is one run of drag.py on one reference and ONE live gate capture; "accepted" means that the real send path (drag.execute_plan and the REAL drag.send_once up to the first touch-down packet,
device functions stubbed, injected clock) would have written the touch-down. The injected clock counts 0.3 s per capture and nothing for the veto: the capture age limit (3.0 s) is NOT proven here.
NOT proven here: a live move on the phone.
"""
from pathlib import Path
import sys
import unittest

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import replay93

SHOTS = replay93.SHOTS
A = SHOTS / 'arena-1214' / 'cmd' if SHOTS else None
HAVE = A is not None and (A / 'c5w2c.ref.raw').is_file() and (SHOTS / 'gods-night' / 'b' / 'cd400.ref.raw').is_file() and (SHOTS / 'free-1218' / 'b_goend28' / 's1.png').is_file() \
    and replay93.REVIEW is not None and (replay93.REVIEW / 'labels.csv').is_file()
OK = ('accepted', 'preflight only: accepted')
NAMES = {'w': 'Water', 'f': 'Fire', 'g': 'Wood', 'l': 'Light', 'd': 'Dark', 'h': 'Heart'}


@unittest.skipUnless(HAVE, 'the recordings of 2026-12-14 to 2026-12-18 or the review store are not on this machine')
class Recorded(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import replay108
        cls.r = replay108
        replay108.use_main_store()
        cls.all = replay108.sends()   # one scan of every actions.log (about 40 s)
        cls.arena = {(s.ref, s.live is not None): s for s in cls.all if s.run == 'arena-1214/cmd'}

    def test_the_arena_attempts_of_2026_12_14_the_commander_sent_by_hand(self):
        """The 9 attempts of the 6 waves (c1w5b, c1w5c carry no mark). Master refused 3 of them for badge readings next to END (c2w3, c5w2b at the reference, c5w2 on the live capture):
        now all pass but c2w3b, whose reference was taken while the enemy-skill dialog covered the board (no END mark can be there: the refusal is right)."""
        want = {'b2w5.ref.raw': OK, 'b3w1.ref.raw': OK, 'b4w2.ref.raw': OK, 'b5w2.ref.raw': OK, 'c2w3.ref.raw': OK, 'c2w3c.ref.raw': OK, 'c5w2.ref.raw': OK, 'c5w2b.ref.raw': OK, 'c5w2c.ref.raw': OK}
        seen = {send.ref: send for send in self.arena.values()}
        self.assertEqual(set(want) | {'c2w3b.ref.raw'}, set(seen))
        for ref, ok in want.items():
            with self.subTest(ref):
                text, _ = self.r.run(seen[ref])
                self.assertIn(text, ok, text)
        text, stage = self.r.run(seen['c2w3b.ref.raw'])
        self.assertEqual(stage, 'reference')
        self.assertIn('GO mark at (0, 4) but no END mark was recognised', text)
        frame = replay93.frame_of(A / 'c2w3b.ref.raw')
        self.assertLess(float(frame[620:1070].mean()), 150)   # the dialog (dark panel with the skill text) covers the board
        import marks
        self.assertIsNone(marks.find_end(frame))

    def test_gods_night_the_exception_sends_and_the_arena_1216_attempt_with_the_wrong_typed_letter(self):
        """諸神 W4 (c37: 2026-12-15), the sends of 2026-12-16 (cd158, cd355, cd377, cd399, cd400, a16b1w4): all accepted now. The attempt of arena 2026-12-16 w4 with the plan letter `l` where a Heart stands is refused:
        a typo of the plan, not a gap."""
        wanted = ('c37.ref.raw', 'cd158.ref.raw', 'cd355.ref.raw', 'cd377.ref.raw', 'cd399.ref.raw', 'cd400.ref.raw', 'a16b1w4.ref.raw')
        sends = {s.ref: s for s in self.all if s.run == 'gods-night/b'}
        for ref in wanted:
            with self.subTest(ref):
                text, _ = self.r.run(sends[ref])
                self.assertIn(text, OK, text)
        arena = [s for s in self.all if s.run == 'arena-1216/b1' and s.ref == 'w4.ref.raw']
        self.assertEqual(len(arena), 1)
        text, _ = self.r.run(arena[0])
        self.assertIn('The plan has l at (0, 4) but the rune under the mark is Heart (symbol)', text)

    def test_the_planning_side_of_the_tools_reads_the_arena_boards(self):
        """turn.mark_info and turn.ordinary (spin.sh and turn.py plan with them) on the reference captures of the six arena waves: every one reads (the neighbours of the marks pass the spill rule of work order 80);
        the reference taken under the enemy-skill dialog (c2w3b) stops `go_mark_without_end_mark`. NOT closed (report, "what stays refused"): 3 of 23 other raw references and 9 of 31 png references of the
        recordings stop at a neighbour of a mark (`unknown_or_special_cell`): replay108.py --planning."""
        seen = {send.ref: send for send in self.arena.values()}
        for ref in ('b2w5.ref.raw', 'b3w1.ref.raw', 'b4w2.ref.raw', 'b5w2.ref.raw', 'c2w3.ref.raw', 'c2w3c.ref.raw', 'c5w2.ref.raw', 'c5w2b.ref.raw', 'c5w2c.ref.raw'):
            with self.subTest(ref):
                self.assertEqual(self.r.planning_check(seen[ref]), 'ok')
        self.assertEqual(self.r.planning_check(seen['c2w3b.ref.raw']), 'STOP go_mark_without_end_mark')

    def test_the_veto_of_the_tools_passes_every_real_pair_but_the_one_that_is_another_board(self):
        """Master's veto of spin.sh and turn.py is np.array_equal of the two boards: 0 of 59 real pairs pass it. marked_board.check: 58 of 59; the pair that fails is c2w3b (the live capture shows another board)."""
        pairs = [s for s in self.all if s.live]
        self.assertGreaterEqual(len(pairs), 59)
        exact = passed = 0
        refused = []
        for send in pairs:
            same, problem = self.r.tool_veto(send)
            exact += same
            if problem is None:
                passed += 1
            else:
                refused.append((send.ref, problem))
        self.assertEqual(exact, 0)
        self.assertEqual([r for r, _ in refused], ['c2w3b.ref.raw'])
        self.assertIn('the board changed outside the GO and END marks', refused[0][1])
        self.assertEqual(passed, len(pairs) - 1)

    def test_a_board_that_changed_between_the_captures_fails_the_tool_veto_on_the_recorded_pairs(self):
        import drag
        import marked_board
        import special_cells
        tested = 0
        for send in self.all:
            if not send.live or send.ref not in ('b3w1.ref.raw', 'c5w2c.ref.raw', 'c37.ref.raw', 'cd400.ref.raw'):
                continue
            folder = SHOTS / send.run
            plan = (folder / send.plan).read_text(encoding='utf-8-sig', errors='replace')
            route = replay93.route_of(plan)
            go, end = route[0], route[-1]
            planning, live = replay93.frame_of(folder / send.ref), replay93.frame_of(folder / send.live)
            letters = special_cells.plan_letters(plan)
            labels = [NAMES[letters[(x, y)]] for y in range(5) for x in range(6)]
            exempt = {c: n for c, n in ((go, marked_board.colour_under(planning, 'go', go)), (end, marked_board.colour_under(planning, 'end', end))) if n}
            self.assertIsNone(marked_board.check(drag.board(planning), live, (go, end), exempt, labels), send.ref)
            others = [(x, y) for y in range(5) for x in range(6) if (x, y) not in (go, end)]
            for number, cell in enumerate(others):
                source = others[(number * 7 + 3) % len(others)]
                if labels[source[1] * 6 + source[0]] == labels[cell[1] * 6 + cell[0]]:
                    continue
                changed = live.copy()
                changed[620 + 90 * cell[1]:620 + 90 * cell[1] + 90, 90 * cell[0]:90 * cell[0] + 90] = live[620 + 90 * source[1]:620 + 90 * source[1] + 90, 90 * source[0]:90 * source[0] + 90]
                with self.subTest(send.ref, cell=cell, source=source):
                    self.assertIsNotNone(marked_board.check(drag.board(planning), changed, (go, end), exempt, labels))
                    tested += 1
        self.assertGreater(tested, 40)   # 4 sends, about 12 changed cells each, different colours

if __name__ == '__main__':
    unittest.main()
