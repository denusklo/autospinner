"""Work order 93, item 1: the END mark from the red sparks alone (issues #9, #10, #40).

Replay-proven on the recorded frames of the main folder (phone/screenshots, read only; skipped when they are not there):
  positives  gods-night/b m355 (Light rune), m158, m377 (Dark rune with an eye badge), m399 (glass-shield Wood), m400 (badge rune of a 30-Water board) and six sends that passed before
             (m37, m97, m117, m178, m218, m356), the arena boards b2w5, b3w1, b4w2, b5w2: END = the last cell of the plan route.
  negatives  frames of the same run that show an overlay and must NOT give an END (frost and snow with flame badges m373, burn columns m390 m389, grid m368, shocked runes m32,
             the 虛之印記 flower m303); one sweep over the frames m300 to m399 of the run without a GO tag.
  gate       the special-cell gate (PreTouch) passes these refs and the live capture of m377 without the commander's exception; a missing END and a wrong plan colour still refuse.
NOT proven here: a move through the tool path on the phone (the sends of 12-16 landed under the commander's exceptions: see the report of work order 93).
"""
import os
import re
import shutil
import sys
import tempfile
import unittest
from collections import namedtuple
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import marks
import replay93
from replay93 import paint_out_sparks
import special_cells

SHOTS = replay93.SHOTS
B = SHOTS / 'gods-night' / 'b' if SHOTS else None
REVIEW = replay93.REVIEW
ARENA = {'b2w5': (4, 4), 'b3w1': (1, 4), 'b4w2': (5, 1), 'b5w2': (2, 1)}
HAVE = B is not None and (B / 'm355.ref.png').is_file() and (SHOTS / 'arena-1214' / 'cmd' / 'b2w5.ref.raw').is_file()


def plan_ends(path):
    route = replay93.route_of(Path(path).read_text(encoding='utf-8', errors='replace'))
    return route[0], route[-1]


@unittest.skipUnless(HAVE, 'the recordings of 2026-12-14 to 2026-12-16 are not on this machine')
class EndFromSparks(unittest.TestCase):
    def test_the_five_missed_ends_are_found_where_the_plan_ends(self):
        for name in ('m355', 'm158', 'm377', 'm399', 'm400'):
            with self.subTest(name):
                frame = cv2.imread(str(B / f'{name}.ref.png'))
                go, end = plan_ends(B / f'{name}.plan')
                self.assertEqual(marks.find_go(frame), go)
                self.assertEqual(marks.find_end(frame), end)

    def test_the_sends_that_passed_before_still_find_their_end(self):
        for name in ('m37', 'm97', 'm117', 'm178', 'm218', 'm356'):
            with self.subTest(name):
                frame = cv2.imread(str(B / f'{name}.ref.png'))
                go, end = plan_ends(B / f'{name}.plan')
                self.assertEqual((marks.find_go(frame), marks.find_end(frame)), (go, end))
        for name, end in ARENA.items():
            with self.subTest(name):
                self.assertEqual(marks.find_end(replay93.frame_of(SHOTS / 'arena-1214' / 'cmd' / f'{name}.ref.raw')), end)

    def test_the_sparks_of_the_neighbour_count_for_the_end_cell_only(self):
        """m399: END 5,3 and its neighbour 5,2: the ring test saw 8 against 6, the sparks test sees at least 5 against at most 2. Same for m400 (END 5,4)."""
        for name, end, neighbours in (('m399', (5, 3), [(5, 2), (5, 4), (4, 3)]), ('m400', (5, 4), [(4, 4), (5, 3), (4, 3)])):
            sparks = marks.spark_scores(cv2.imread(str(B / f'{name}.ref.png')))
            self.assertGreaterEqual(sparks[end[1], end[0]], 5)
            for x, y in neighbours:
                self.assertLessEqual(sparks[y, x], 2, (name, (x, y)))

    def test_turn_takes_start_and_end_from_the_marks_themselves(self):
        """Issue #10: turn.mark_info (the fast loop and spin_one) writes --start and --end from the GO tag and the END sparks: the five frames that stopped with 'GO mark without END mark'."""
        import turn
        # m400 (a 30-Water badge board) is not here: turn.mark_info stops on it with mark_colour_unreadable:3,0 (the colour under the GO tag of a badge board cannot be read by hue); the
        # gate takes the plan letter there (work order 89), the fast loop does not: NOT fixed by work order 93.
        for name in ('m355', 'm158', 'm399'):
            with self.subTest(name):
                go, end = plan_ends(B / f'{name}.plan')
                info = turn.mark_info(cv2.imread(str(B / f'{name}.ref.png')))
                self.assertEqual((info['route'], info['flags'][:2]), ((go, end), [f'--start={go[0]},{go[1]}', f'--end={end[0]},{end[1]}']))

    def test_no_end_on_the_overlay_frames(self):
        for name in ('m373', 'm390', 'm389', 'm368', 'm32', 'm303'):
            with self.subTest(name):
                frame = cv2.imread(str(B / f'{name}.ref.png'))
                self.assertIsNone(marks.find_end(frame))
                self.assertLess(int(marks.spark_scores(frame).max()), marks.SPARK_MIN + 3)

    def test_no_end_on_the_frames_without_go(self):
        bad = []
        for path in sorted(B.glob('m3[0-9][0-9].ref.png')):
            frame = cv2.imread(str(path))
            if frame is not None and frame.shape == (1170, 540, 3) and marks.find_go(frame) is None and marks.find_end(frame) is not None:
                bad.append(path.name)
        self.assertEqual(bad, [])

    def test_a_frame_whose_sparks_are_painted_out_has_no_end(self):
        frame = paint_out_sparks(cv2.imread(str(B / 'm355.ref.png')), (0, 3))
        self.assertIsNone(marks.find_end(frame))
        self.assertEqual(marks.find_go(frame), (2, 4))


@unittest.skipUnless(HAVE and REVIEW is not None and (REVIEW / 'labels.csv').is_file(), 'the recordings of 2026-12-16 or the review store are not on this machine')
class GateReplay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old_data, cls.old_inspect = os.environ.get('TOS_CELLS_DATA'), special_cells.inspect
        replay93.use_main_classifier()

    @classmethod
    def tearDownClass(cls):
        special_cells.inspect = cls.old_inspect
        if cls.old_data is None:
            os.environ.pop('TOS_CELLS_DATA', None)
        else:
            os.environ['TOS_CELLS_DATA'] = cls.old_data

    def test_the_refs_pass_the_gate_without_the_exception(self):
        for name in ('m355', 'm158', 'm399', 'm400'):
            with self.subTest(name):
                first, _, _ = replay93.gate('gods-night/b', name, f'{name}.ref.png')
                self.assertEqual(first, 'ok')

    def test_m377_live_capture_passes_the_badge_rule_on_the_end_cell(self):
        """Before: 'Eye badge (race_badge) without a confident base colour or with another mark: 5,4: Dark/Fire (8 bright-red spikes ...: END mark)'."""
        first, lives, pre = replay93.gate('gods-night/b', 'm377', 'm377.ref.png', ['drag-gate-1797419955425929700.raw'])
        self.assertEqual((first, lives), ('ok', ['ok']))
        self.assertIn('GO/END on a badge board: 5,4', ' '.join(pre.notes))

    def test_m377_with_a_wrong_plan_colour_at_the_end_is_refused(self):
        plan = (B / 'm377.plan').read_text(encoding='utf-8')
        row = re.search(r'^\[TOS\] BOARD_ROW4=(.*)$', plan, re.M)
        cells = row[1].split(',')
        self.assertEqual(cells[5], 'Dark')
        cells[5] = 'Light'   # neither Dark nor Fire
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp) / 'run'
            run.mkdir()
            for name in ('m377.ref.png', 'drag-gate-1797419955425929700.raw'):
                shutil.copy(B / name, run / name)
            (run / 'm377.plan').write_text(plan.replace(row[0], '[TOS] BOARD_ROW4=' + ','.join(cells)), encoding='utf-8')
            old, replay93.SHOTS = replay93.SHOTS, Path(tmp)
            try:
                first, lives, _ = replay93.gate('run', 'm377', 'm377.ref.png', ['drag-gate-1797419955425929700.raw'])
            finally:
                replay93.SHOTS = old
        self.assertNotEqual((first, lives), ('ok', ['ok']))
        self.assertTrue('The plan has' in first or any('not one of the candidates' in t or 'The plan has' in t for t in lives), (first, lives))

    def test_a_go_without_a_found_end_still_refuses(self):
        frame = paint_out_sparks(cv2.imread(str(B / 'm355.ref.png')), (0, 3))
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp) / 'run'
            run.mkdir()
            cv2.imwrite(str(run / 'm355.ref.png'), frame)
            shutil.copy(B / 'm355.plan', run / 'm355.plan')
            old, replay93.SHOTS = replay93.SHOTS, Path(tmp)
            try:
                first, _, _ = replay93.gate('run', 'm355', 'm355.ref.png')
            finally:
                replay93.SHOTS = old
        self.assertIn('GO mark at (2, 4) but no END mark was recognised', first)


Badges = namedtuple('Badges', 'accepted refused unsure')


class NeighbourSpill(unittest.TestCase):
    """The badge rule on the END cell and the cells around it, with an injected badge reader (no frame): the END cell is covered by the plan letter, its 8 neighbours keep the ordinary rule."""
    END = ('Water/Fire', '8 bright-red spikes around the cell (clean cells at most 5): END mark')

    def run_rule(self, refused, letters, accepted_cells=28, end=(5, 4), go=(3, 0)):
        accepted = {(x, y): 'w' for y in range(5) for x in range(6) if (x, y) not in refused and (x, y) != end}
        accepted = dict(list(accepted.items())[:accepted_cells])
        pre = special_cells.PreTouch(None, review=Path('.'), route=[go, end], plan_text='', badger=lambda frame: Badges(dict(accepted), dict(refused), {}))
        pre.letters = dict(letters)
        pre._flagged = []
        try:
            pre._badges(np.zeros((1170, 540, 3), np.uint8), marks.Marks(go, end, set()), set(), None)
            return None
        except special_cells.Refused as refusal:
            return str(refusal)

    def letters(self):
        return {(x, y): 'w' for y in range(5) for x in range(6)}

    def test_the_end_cell_is_accepted_but_its_spilled_neighbour_stays_refused(self):
        """Review 93 round 1 (M): no recorded frame shows a refused neighbour of END, so the neighbour keeps the ordinary rule (the stricter option)."""
        self.assertIsNone(self.run_rule({(5, 4): self.END}, self.letters()))
        refusal = self.run_rule({(5, 4): self.END, (4, 4): self.END}, self.letters())
        self.assertIn('4,4', refusal)
        self.assertIn('END mark', refusal)

    def test_a_neighbour_with_another_reason_is_refused(self):
        refusal = self.run_rule({(5, 4): self.END, (4, 4): ('Water/Fire', 'a grey skull look: Pandora skull')}, self.letters())
        self.assertIn('4,4', refusal)

    def test_a_cell_two_steps_from_end_is_refused(self):
        self.assertIn('3,4', self.run_rule({(5, 4): self.END, (3, 4): self.END}, self.letters()))

    def test_the_end_cell_on_an_ordinary_board_needs_the_plan_colour_among_the_candidates(self):
        letters = self.letters()
        letters[(5, 4)] = 'd'
        self.assertIsNone(self.run_rule({(5, 4): ('Dark/Fire', self.END[1])}, letters, accepted_cells=1))
        letters[(5, 4)] = 'l'
        self.assertIn('not one of the candidates', self.run_rule({(5, 4): ('Dark/Fire', self.END[1])}, letters, accepted_cells=1))

    def test_a_wrong_plan_letter_on_the_end_cell_of_a_badge_board_is_refused(self):
        letters = self.letters()
        letters[(5, 4)] = 'd'
        self.assertIn('not one of the candidates', self.run_rule({(5, 4): self.END}, letters))


if __name__ == '__main__':
    unittest.main()
