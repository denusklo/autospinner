"""Work order 96, item 2 (issue #9 follow-up): the END sparks and their neighbour. Replay-proven on the sends of 2026-12-17 and the frames of 2026-12-16; NOT phone-proven.

  yz-1217/w2o  (m5 of the 異轉 stage): END at 1,4 (Fire), the reader flagged the neighbour 2,4 `Light$`: refused "no user answer". The plan file has no BOARD_ROW lines.
  yz-1217/w4i  : END at 0,3 (Light), the neighbour 0,2 `Light$`: refused.
  yz-1217/w4g  : END at 2,0 on an enhanced Heart: "the colour under the mark is not readable" (twice).
  gods-night/b/m400 (2026-12-16): all Water after 鏖殺公; the END sparks pull the median hue of base_colour to Light; the GO tag hides the colour of 3,0 (mark_info stopped).
The recordings are read only from the main folder; the tests are skipped when they are not there.
"""
import os
from pathlib import Path
import re
import subprocess as sp
import sys
import unittest

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / 'phone/tools'))
import drag
import marks
import shock_colour
import special_cells
import turn


def shots():
    found = [Path(os.environ['TOS_SHOTS'])] if os.environ.get('TOS_SHOTS') else [ROOT / 'phone/screenshots']
    done = sp.run(['git', '-C', str(ROOT), 'rev-parse', '--path-format=absolute', '--git-common-dir'], capture_output=True, text=True)
    if done.returncode == 0:
        found.append(Path(done.stdout.strip()).parent / 'phone' / 'screenshots')
    return next((c for c in found if (c / 'yz-1217').is_dir()), None)


SHOTS = shots()
Y = SHOTS / 'yz-1217' if SHOTS else None
B = SHOTS / 'gods-night/b' if SHOTS else None
SKIP = unittest.skipIf(SHOTS is None or not (Y / 'w2o.ref.png').is_file(), 'the recordings of 2026-12-17 (yz-1217) are not on this machine')


def frame(name):
    return shock_colour.load(Y / name)


def letters(name):
    rows = [line.split() for line in (Y / name).read_text().splitlines() if line.strip()][:5]
    return {(x, y): rows[y][x] for y in range(5) for x in range(6)}


def pre(name, plan=None, shocked=()):
    text = (Y / plan).read_text(encoding='utf-8-sig') if plan else ''
    return special_cells.PreTouch(None, review=None, inspector=lambda f: [], route=drag.route(text) if text else None, plan_text=text, shocked=shocked)


@SKIP
class Reading(unittest.TestCase):
    def test_the_sparks_of_end_spill_on_the_neighbour_and_it_reads_light(self):
        for name, end, neighbour in (('w2o.ref.png', (1, 4), (2, 4)), ('w4i.ref.png', (0, 3), (0, 2))):
            with self.subTest(name):
                f = frame(name)
                self.assertEqual(marks.find_end(f), end)
                self.assertIn(neighbour, marks.spill_cells(f, end))
                colour, share = marks.end_neighbour_colour(f, end, neighbour)
                self.assertEqual(colour, 'Light')
                self.assertGreaterEqual(share, 0.95)
                self.assertLessEqual(marks.spill_red(f, end, neighbour), 0.01)

    def test_the_sparks_are_painted_out_and_only_the_sparks(self):
        f = frame('w4i.ref.png')
        clean, count = marks.clean_sparks(f, (0, 3))
        self.assertGreaterEqual(count, 4)
        changed = np.abs(clean.astype(int) - f.astype(int)).sum(2) > 0
        self.assertLess(float(changed[620:1070].mean()), 0.05)    # a few percent of the board at most
        self.assertEqual(int(changed[:620].sum() + changed[1070:].sum()), 0)   # nothing outside the board

    def test_the_end_cell_of_the_enhanced_heart_needs_the_typed_board(self):
        f = frame('w4g.ref.png')
        self.assertIsNone(marks.base_colour(f, 2, 0))
        self.assertEqual(marks.end_colour(f, (2, 0), letters('w4g.board')), ('Heart', 'plan'))
        name, why = marks.end_colour(f, (2, 0), None)
        self.assertIsNone(name)
        self.assertIn('plan has no letter', why)

    def test_a_typed_board_that_disagrees_gives_no_colour_for_the_end_cell(self):
        f = frame('w4g.ref.png')
        wrong = letters('w4g.board')
        for cell in ((0, 3), (1, 3), (3, 3), (4, 3), (3, 2)):
            wrong[cell] = 'w' if wrong[cell] != 'w' else 'f'
        name, why = marks.end_colour(f, (2, 0), wrong)
        self.assertIsNone(name)
        self.assertIn('disagrees with the picture', why)

    def test_too_few_readable_cells_give_no_colour(self):
        f = frame('w4g.ref.png')
        name, why = marks.end_colour(f, (2, 0), {(2, 0): 'h', (0, 0): 'l'})
        self.assertIsNone(name)
        self.assertIn('other cells read with confidence', why)

    def test_the_vote_comes_before_the_median_hue_m400(self):
        """gods-night m400 (2026-12-16): all Water; the END sparks pull the median hue of base_colour to Light."""
        f = shock_colour.load(B / 'm400.ref.png')
        self.assertEqual(marks.base_colour(f, 5, 4), 'Light')   # the old reading, wrong
        self.assertEqual(marks.end_colour(f, (5, 4)), ('Water', 'cleaned'))


@SKIP
class Gate(unittest.TestCase):
    def test_w2o_the_neighbour_is_explained_by_the_sparks(self):
        p = pre('w2o', 'w2o.plan')
        f = frame('w2o.ref.png')
        left = p.known_marks(f, [(2, 4, 'Light$')])
        self.assertEqual(left, [])
        self.assertTrue(any('2,4' in n and 'END sparks spilling over from 1,4' in n for n in p.notes), p.notes)

    def test_w4i_the_neighbour_is_explained_and_the_plan_letter_must_agree(self):
        f = frame('w4i.ref.png')
        p = pre('w4i', 'w4i.plan')
        self.assertEqual(p.known_marks(f, [(0, 2, 'Light$')]), [])
        text = (Y / 'w4i.plan').read_text(encoding='utf-8-sig')
        wrong = re.sub(r'(\[TOS\] BOARD_ROW2=)Light', r'\1Water', text)
        self.assertNotEqual(wrong, text)
        q = special_cells.PreTouch(None, review=None, inspector=lambda x: [], route=drag.route(wrong), plan_text=wrong)
        with self.assertRaisesRegex(special_cells.Refused, 'plan has w at .*0, 2.*next to the END mark is Light'):
            q.known_marks(f, [(0, 2, 'Light$')])

    def test_w4g_the_end_cell_on_the_enhanced_heart_passes_with_the_typed_board(self):
        f = frame('w4g.ref.png')
        p = pre('w4g', 'w4g.plan')
        self.assertEqual(p.known_marks(f, []), [])
        self.assertTrue(any('END mark' in n and 'Heart' in n and 'typed board' in n for n in p.notes), p.notes)

    def test_w4g_with_a_wrong_letter_at_end_is_refused(self):
        f = frame('w4g.ref.png')
        text = (Y / 'w4g.plan').read_text(encoding='utf-8-sig')
        wrong = re.sub(r'(\[TOS\] BOARD_ROW0=[^,]*,[^,]*,)Heart', r'\1Water', text)
        self.assertNotEqual(wrong, text)
        q = special_cells.PreTouch(None, review=None, inspector=lambda x: [], route=drag.route(wrong), plan_text=wrong)
        if not turn.enhanced_letters(f, [(2, 0)]):
            self.skipTest('the enhanced-rune classifier data is not on this machine')
        with self.assertRaisesRegex(special_cells.Refused, 'colour signature of Heart'):
            q.known_marks(f, [])

    def test_a_flag_that_is_not_a_lone_dollar_stays_refused(self):
        f = frame('w2o.ref.png')
        for label in ('Light^', 'Light$^', 'Water$', 'Light+', 'Dark$'):
            with self.subTest(label):
                left = pre('w2o', 'w2o.plan').known_marks(f, [(2, 4, label)])
                self.assertEqual(left, [(2, 4, label)])

    def test_a_cell_that_the_sparks_do_not_reach_stays_refused(self):
        f = frame('w2o.ref.png')
        left = pre('w2o', 'w2o.plan').known_marks(f, [(5, 0, 'Light$')])
        self.assertEqual(left, [(5, 0, 'Light$')])

    def test_a_fire_hazard_or_other_red_on_the_neighbour_stays_refused(self):
        """Paint a flame band over the neighbour: its red outside the sparks is above the limit, the flag is no longer explained by the sparks."""
        f = frame('w2o.ref.png').copy()
        x, y = 2, 4
        cell = f[620 + 90*y:620 + 90*y + 90, 90*x:90*x + 90]
        cell[55:90, :, :] = (20, 40, 235)   # BGR: bright red-orange band over the lower third of the cell
        self.assertGreater(marks.spill_red(f, (1, 4), (2, 4)), special_cells.END_SPILL_RED)
        left = pre('w2o', 'w2o.plan').known_marks(f, [(2, 4, 'Light$')])
        self.assertEqual(left, [(2, 4, 'Light$')])

    def test_a_shocked_neighbour_is_not_taken_for_a_spill(self):
        p = pre('w2o', 'w2o.plan')
        f = frame('w2o.ref.png')
        original = marks.halo_cells
        marks.halo_cells = lambda fr: {(2, 4)}
        try:
            self.assertEqual(p.known_marks(f, [(2, 4, 'Light$')]), [(2, 4, 'Light$')])
        finally:
            marks.halo_cells = original

    def test_a_fire_neighbour_of_end_is_refused_because_its_body_is_red(self):
        """The stricter side: a Fire rune is red itself, so the spill rule never explains it (it stays a refusal for the commander)."""
        f = frame('w2o.ref.png')
        self.assertGreater(marks.spill_red(f, (1, 4), (1, 3)), 0.3)   # 1,3 is a Fire rune next to END 1,4
        self.assertEqual(pre('w2o', 'w2o.plan').known_marks(f, [(1, 3, 'Fire$')]), [(1, 3, 'Fire$')])


@SKIP
class Turn(unittest.TestCase):
    def test_m400_mark_info_names_go_and_end_as_water(self):
        info = turn.mark_info(shock_colour.load(B / 'm400.ref.png'))
        self.assertEqual(info['exempt'], {(3, 0): 'Water', (5, 4): 'Water'})
        self.assertEqual(info['route'], ((3, 0), (5, 4)))

    def test_the_other_recorded_boards_keep_their_colours(self):
        for name, want in (('m399.ref.png', {(3, 4): 'Wood', (5, 3): 'Wood'}), ('m355.ref.png', {(2, 4): 'Wood', (0, 3): 'Light'}), ('m158.ref.png', {(1, 3): 'Light', (5, 4): 'Water'})):
            with self.subTest(name):
                self.assertEqual(turn.mark_info(shock_colour.load(B / name))['exempt'], want)

    def test_the_spill_neighbour_is_passed_to_the_solver_as_its_colour(self):
        got, lines = turn.end_spill_marks(frame('w2o.ref.png'), [(3, 0, 'Wood+'), (2, 4, 'Light$')])
        self.assertEqual(got, {(2, 4): 'l'})
        self.assertTrue(any('END sparks spilling over from 1,4' in line for line in lines), lines)
        self.assertEqual(turn.end_spill_marks(frame('w2o.ref.png'), [(3, 0, 'Wood+')]), ({}, []))


if __name__ == '__main__':
    unittest.main()
