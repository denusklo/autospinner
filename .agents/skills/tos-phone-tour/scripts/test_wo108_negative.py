"""Work order 108 (issues #10, #9, #40): the negative tests on the recorded frames: a wrong plan letter under GO or END, a route that does not run from GO to END, the free-stage sets, other marks (test_wo108_replay.py has the table).

Needs the recordings of the main folder (phone/screenshots: arena-1214/cmd, arena-1216/b1, gods-night/b, free-1218) and the review store; the whole class is skipped without them (3 test methods here; the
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
        cls.arena = {(s.ref, s.live is not None): s for s in replay108.sends(runs=('arena-1214/cmd',))}

    def test_a_wrong_plan_letter_under_go_or_end_and_a_route_that_does_not_run_from_go_to_end_fail_the_real_send_path(self):
        import re
        send = next(s for s in self.arena.values() if s.ref == 'c5w2c.ref.raw')
        plan = (A / send.plan).read_text(encoding='utf-8-sig')
        self.assertIn(self.r.run(send)[0], OK)
        rows = {int(m[1]): m[2].split(',') for m in re.finditer(r'^\[TOS\] BOARD_ROW(\d)=(.*)$', plan, re.M)}
        letters = {v: k for k, v in NAMES.items()}
        refused = 0
        for cell, mark in (((2, 2), 'GO'), ((4, 3), 'END')):
            right = rows[cell[1]][cell[0]]
            for wrong in NAMES.values():
                if wrong == right:
                    continue
                edited = dict(rows)
                edited[cell[1]] = [wrong if i == cell[0] else c for i, c in enumerate(rows[cell[1]])]
                text = re.sub(r'^\[TOS\] BOARD_ROW(\d)=.*$', lambda m: f'[TOS] BOARD_ROW{m[1]}=' + ','.join(edited[int(m[1])]), plan, flags=re.M)
                with self.subTest(mark=mark, wrong=wrong):
                    result, _ = self.r.run(send, plan_text=text)
                    self.assertRegex(result, rf'The plan has {letters[wrong]} at \({cell[0]}, {cell[1]}\)')
                    refused += 1
        self.assertEqual(refused, 10)
        route = re.search(r'^\[TOS\] PATH=(.*)$', plan, re.M)
        reversed_plan = plan.replace(route[0], '[TOS] PATH=' + ' '.join(reversed(route[1].split())))
        result, stage = self.r.run(send, plan_text=reversed_plan)
        self.assertEqual(stage, 'reference')
        self.assertIn('The plan runs (4, 3) to (2, 2); the GO mark is at (2, 2) and the END mark at (4, 3)', result)

    def test_the_free_stage_sets_pass_with_the_right_letters_and_refuse_every_wrong_letter_under_go_and_end(self):
        """free-1218/LABELS.md section b: GO and END on a Wood/Light rune with the eye badge (team 1-30), on two enhanced Hearts with the butterfly badge (1-28, `GO on an enhanced Heart`), on plain Fire/Wood (1-29).
        Master accepted any letter under GO of the 1-28 set (5 of 5) and Fire under its END. Now none."""
        for name in self.r.FREE_SETS:
            for first, second in ((0, 1), (3, 6)):
                with self.subTest(name, first=first, second=second):
                    self.assertEqual(self.r.free_gate(name, first=first, second=second), 'ok')
        right = self.r.FREE_SETS['b_goend28']
        wrong_accepted = []
        for cell in right:
            for letter in NAMES:
                if letter == right[cell]:
                    continue
                result = self.r.free_gate('b_goend28', {cell: letter})
                if result == 'ok':
                    wrong_accepted.append((cell, letter))
        self.assertEqual(wrong_accepted, [])
        for name, cells in (('b_goend', self.r.FREE_SETS['b_goend']), ('b_goend29', self.r.FREE_SETS['b_goend29'])):
            for cell, right_letter in cells.items():
                for letter in 'wfgldh':
                    if letter != right_letter:
                        self.assertNotEqual(self.r.free_gate(name, {cell: letter}), 'ok', (name, cell, letter))

    def test_the_marks_are_not_found_on_the_other_screens_with_a_mark_of_their_own(self):
        """A mark taken for GO or END: the position brackets (the 15 references of the seven W1 sends, order 107), the buoy (起動浮標), the shock frames, the glass shields and the position frames of the free
        stage (every one of the 8 captures of each set) carry no GO and no END (marks.find_go / find_end). A sweep of the 3,118 frames of the main folder (builder, once) found GO or END on 213: every one
        a GO/END board of the sends above (203 with both marks) or a frame with one mark of such a board (10); none of the frames of this list."""
        import marks
        import replay107
        paths = [replay107.B / a.ref for a in replay107.attempts()]
        free = SHOTS / 'free-1218'
        for name in ('a_dark', 'a_fire', 'a_light', 'a_water', 'a_wood', 'c_glass', 'c_glass_d', 'c_glass_f', 'c_glass_g', 'c_glass_l', 'd_pos', 'e_buoy'):
            paths += [free / name / f's{i}.png' for i in range(1, 9)]
        found, read = [], 0
        for path in paths:
            if not path.is_file():
                continue
            frame = replay93.frame_of(path)
            if frame.shape[:2] == (2340, 1080):
                frame = cv2.resize(frame, (540, 1170), interpolation=cv2.INTER_AREA)
            read += 1
            if marks.find_go(frame) or marks.find_end(frame):
                found.append((path.name, marks.find_go(frame), marks.find_end(frame)))
        self.assertGreaterEqual(read, 90)
        self.assertEqual(found, [])


if __name__ == '__main__':
    unittest.main()
