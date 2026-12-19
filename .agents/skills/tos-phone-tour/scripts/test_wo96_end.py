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
import unittest.mock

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

    def test_the_end_cell_of_the_enhanced_heart_is_read_by_its_symbol(self):
        """w4g (2026-12-17): no hue vote on a pale enhanced Heart; the symbol reads it (review 96 round 1: the typed letter no longer names the colour)."""
        f = frame('w4g.ref.png')
        self.assertIsNone(marks.base_colour(f, 2, 0))
        self.assertEqual(marks.end_colour(f, (2, 0), letters('w4g.board')), ('Heart', 'symbol'))
        self.assertEqual(marks.end_colour(f, (2, 0), None), ('Heart', 'symbol'))   # no typed board needed

    def test_a_vote_and_a_symbol_that_differ_give_no_answer(self):
        f = frame('w4g.ref.png')
        import symbol_runes
        with unittest.mock.patch.object(marks, 'read_cell', return_value=('Light', 0.9)):
            name, why = marks.end_colour(f, (2, 0))
        self.assertIsNone(name)
        self.assertIn('conflict', why)
        self.assertEqual(symbol_runes.read_symbol(marks.clean_sparks(f, (2, 0))[0], 2, 0)[0], 'Heart')

    def test_nothing_reads_gives_no_colour(self):
        f = frame('w4g.ref.png').copy()
        f[620:710, 180:270] = 40   # END cell 2,0 painted out: no vote, no symbol, no hue
        name, why = marks.end_colour(f, (2, 0))
        self.assertIsNone(name)
        self.assertIn('no colour can be read', why)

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

    def test_w4g_the_end_cell_on_the_enhanced_heart_passes_by_its_symbol(self):
        f = frame('w4g.ref.png')
        p = pre('w4g', 'w4g.plan')
        self.assertEqual(p.known_marks(f, []), [])
        self.assertTrue(any('END mark' in n and 'Heart' in n and 'symbol of the rune' in n for n in p.notes), p.notes)

    def test_w4g_with_a_wrong_letter_at_end_is_refused_with_or_without_the_cell_model(self):
        """Review 96 round 1 (M): the veto must not fail open. The symbol reader needs no cell model, so every wrong letter is refused on any machine."""
        f = frame('w4g.ref.png')
        text = (Y / 'w4g.plan').read_text(encoding='utf-8-sig')
        for wrong in ('Water', 'Fire', 'Wood', 'Light', 'Dark'):
            with self.subTest(wrong):
                changed = re.sub(r'(\[TOS\] BOARD_ROW0=[^,]*,[^,]*,)Heart', lambda m: m[1] + wrong, text)
                self.assertNotEqual(changed, text)
                q = special_cells.PreTouch(None, review=None, inspector=lambda x: [], route=drag.route(changed), plan_text=changed)
                with self.assertRaisesRegex(special_cells.Refused, r'plan has . at \(2, 0\) but the rune under the mark is Heart \(symbol\)'):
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


FREE = SHOTS / 'free-1218' if SHOTS else None


@unittest.skipIf(FREE is None or not (FREE / 'b_goend28/s1.png').is_file(), 'free-1218 is not on this machine')
class FreeStage(unittest.TestCase):
    """Review 96 round 1: the free-stage GO and END series of 2026-12-18 (8 captures each; the operator's own runes: eye badges; END and GO marks on each rune kind)."""
    def ends(self, folder):
        out = []
        for i in range(1, 9):
            f = shock_colour.load(FREE / folder / f's{i}.png')
            found = marks.analyse(f)
            self.assertEqual((found.go, found.end), ((0, 0), (5, 4)), (folder, i))
            out.append((f, marks.end_colour(f, found.end)))
        return out

    def test_end_on_an_enhanced_heart_reads_heart_on_all_eight_captures_where_the_median_hue_said_light_and_water(self):
        for f, got in self.ends('b_goend28'):
            self.assertEqual(got, ('Heart', 'symbol'))
        self.assertIn(marks.base_colour(shock_colour.load(FREE / 'b_goend28/s1.png'), 5, 4), ('Light', 'Water', None))   # the old reading: wrong

    def test_plain_end_runes_read_by_the_vote(self):
        self.assertEqual({got for f, got in self.ends('b_goend')}, {('Light', 'cleaned')})
        self.assertEqual({got for f, got in self.ends('b_goend29')}, {('Wood', 'cleaned')})

    def test_the_typed_letter_at_end_on_the_enhanced_heart_must_be_heart(self):
        frame_ = shock_colour.load(FREE / 'b_goend28/s1.png')
        for letter, ok in (('h', True), ('l', False), ('w', False), ('f', False)):
            with self.subTest(letter):
                rows = [['w'] * 6 for _ in range(5)]
                rows[4][5] = letter
                names = {'w': 'Water', 'l': 'Light', 'h': 'Heart', 'f': 'Fire'}
                text = '\n'.join(f'[TOS] BOARD_ROW{y}=' + ','.join(names[c] for c in row) for y, row in enumerate(rows))
                text += '\n[TOS] PATH=0,0 1,0 2,0 3,0 4,0 5,0 5,1 5,2 5,3 5,4\n[TOS] DRY_RUN=1\n'
                p = special_cells.PreTouch(None, review=None, inspector=lambda x: [], route=drag.route(text), plan_text=text)
                if ok:
                    p._end_cell_agrees(frame_, (5, 4), False)
                else:
                    with self.assertRaises(special_cells.Refused):
                        p._end_cell_agrees(frame_, (5, 4), False)


@SKIP
class Turn(unittest.TestCase):
    def test_m400_mark_info_names_go_and_end_as_water(self):
        info = turn.mark_info(shock_colour.load(B / 'm400.ref.png'))
        self.assertEqual(info['exempt'], {(3, 0): 'Water', (5, 4): 'Water'})
        self.assertEqual(info['route'], ((3, 0), (5, 4)))

    def test_end_on_a_pale_enhanced_rune_is_named_by_mark_info_by_its_symbol(self):
        """The refusal that round 2 opened on the tool path (review 96 round 2, M): `turn.mark_info` stopped with mark_colour_unreadable on yz-1217 w4g (END 2,0 on an enhanced Heart) before; it names
        END Heart now (the symbol alone, no typed board). The same on w4f. The hand send of the same board (13:07 of 12-17, plan w4g, END typed Heart) landed."""
        for name in ('w4g.ref.png', 'w4f.ref.png'):
            if not (Y / name).is_file():
                self.skipTest(name)
            info = turn.mark_info(frame(name))
            self.assertEqual(info['route'], ((2, 4), (2, 0)), name)
            self.assertEqual(info['exempt'][(2, 0)], 'Heart', name)

    def test_end_on_a_cell_that_reads_nothing_still_stops_mark_info(self):
        f = frame('w4g.ref.png').copy()
        f[620:710, 180:270] = 40   # END cell 2,0 painted out: no vote, no symbol, no hue; the sparks (outside the cell body) still find END
        with self.assertRaises(turn.Stop):
            turn.mark_info(f)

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
