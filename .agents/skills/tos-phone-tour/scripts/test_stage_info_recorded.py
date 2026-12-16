"""Work order 92, review rounds 1 and 2, on the RECORDED frames of relic9/C and relic9/S*: portraits, the icon counter, and the OCR of new texts. Needs the local archive
TOS_SHOTS (skipped without it). Split from test_stage_info_strict.py to keep each file well under the time limit."""
import os
from pathlib import Path
import unittest

import ocr_cache
ocr_cache.install()

import stage_reader as R  # noqa: E402
from test_stage_info import HAVE, SEED, SHOTS  # noqa: E402


@unittest.skipUnless(HAVE and (SHOTS / 'relic9/C/w5_x.png').is_file(), 'local screenshot archive not present (set TOS_SHOTS)')
class RecordedRound2(unittest.TestCase):
    """The frames that the operator recorded after the first snapshot (relic9/C: WAVE 5 has two enemies)."""
    C = SHOTS / 'relic9' / 'C'

    def test_the_second_enemy_of_wave_five_is_found(self):
        f = R.load(self.C / 'w5_x.png')
        self.assertEqual([(q['x0'], q['selected']) for q in R.portraits(f)], [(303, True), (596, False)])
        g = R.load(self.C / 'w5b_01.png')
        self.assertEqual([q['selected'] for q in R.portraits(g)], [False, True], 'with the second one selected')
        self.assertIsNotNone(R.icon_count(g), 'a selected portrait is found, so the icons can be counted')

    def test_the_icon_counter_on_frames_where_the_count_is_known(self):
        """Review 92 round 2, Medium 1: the counter broke when the left edge of the portrait moved 2 px. It counts from the centre of the gold marker. Counts below were
        made by eye on the crops (reviewer) or are the number of skill rows of the hand reading."""
        R1, D = SHOTS / 'relic9', SHOTS / 'diva' / 'hl'
        known = {R1 / 'p03.png': 3, R1 / 'p05.png': 3, R1 / 'w2_02.png': 3, self.C / 'w2_02.png': 3, self.C / 'w8c.png': 3, self.C / 'bo2_01.png': 3, self.C / 'w7_05.png': 3,
                 self.C / 'w6_04.png': 3, self.C / 'bo3_05.png': 3, SHOTS / 'relic9/S2/bo_02.png': 3,
                 D / 'c02.png': 4, D / 'd00.png': 4, D / 'b05.png': 4, D / 'b06.png': 4, D / 'd03.png': 4, D / 'd05.png': 4, D / 'c05.png': 4}
        checked = 0
        for path, want in known.items():
            if not path.is_file():
                continue
            checked += 1
            self.assertEqual(R.icon_count(R.load(path)), want, path.name)
        self.assertGreaterEqual(checked, 12)

    def test_icons_equal_closed_skill_rows_on_named_frames(self):
        """Named frames (no sweep of a folder that grows): a complete list, every row closed, the number of icons beside the portrait equals the number of rows."""
        R1 = SHOTS / 'relic9'
        for name, rows in (('C/w3_06', 3), ('C/w3_x', 3), ('C/w4_x', 3), ('C/w4r_x', 3), ('C/w5_x', 3), ('C/w7_03', 3), ('S1/w7_03', 2), ('p03', 3)):
            f = R.load(R1 / (name + '.png'))
            hs = [h for h in R.headers(f) if h['kind'] == 'skill' and 1530 <= h['y'] <= 1940]
            self.assertEqual((len(hs), R.icon_count(f)), (rows, rows), name)

    def test_four_portraits_of_the_random_wave_with_wide_icons(self):
        """Review 92 round 3, High: the icon of the second column joined the next portrait (gap 5 px) and the block was thrown away; the cut fourth portrait was taken for a
        full one. S7/rn_*: 3 portraits and the cut 4th."""
        for name in ('rn_1', 'rn_2', 'rn_x'):
            got = R.portraits(R.load(SHOTS / 'relic9' / 'S7' / (name + '.png')))
            self.assertEqual([(q['x0'], q['cut']) for q in got], [(64, False), (357, False), (651, False), (890, True)], name)
            self.assertTrue(got[0]['selected'])
        # the rows that were right stay right
        self.assertEqual([q['x0'] for q in R.portraits(R.load(SHOTS / 'diva/hl/c02.png'))], [64, 357, 650, 944])
        self.assertEqual([q['x0'] for q in R.portraits(R.load(self.C / 'w5_x.png'))], [303, 596])

    def test_a_cut_portrait_is_found_on_every_recorded_row_of_4_and_never_on_the_others(self):
        """The walk is honest about a row that shows more enemies than it holds: it needs the cut portrait to be found, also when only a sliver shows."""
        D = SHOTS / 'diva' / 'hl'
        for path in (D / 'c02.png', D / 'c13.png', D / 'c14.png', SHOTS / 'relic9/S7/rn_1.png', SHOTS / 'relic9/S7/rn_2.png', SHOTS / 'relic9/A/ra_02.png'):
            if not path.is_file():
                continue
            got = R.portraits(R.load(path))
            self.assertEqual([q['cut'] for q in got], [False, False, False, True], path.name)
        for path in (SHOTS / 'relic9/p05.png', self.C / 'w5_x.png', D / 'd00.png', self.C / 'w3_x.png', self.C / 'w5b_01.png'):
            self.assertFalse(any(q['cut'] for q in R.portraits(R.load(path))), path.name)
        self.assertTrue((D / 'c14.png').is_file() and (D / 'c13.png').is_file())

    def test_a_plain_line_under_the_skill_rows_is_a_skill(self):
        """Review 92 round 3, Medium: S1/bo_03 shows `攻前盾：...` under 【無法控制】 with an icon of its own (3 icons, 2 rows with a triangle). The line starts at x 79 and was dropped."""
        eng = R.new_engine()
        known = R.load_known(SEED)
        for name in ('bo_03', 'bo_04'):
            f = R.load(SHOTS / 'relic9' / 'S1' / (name + '.png'))
            phases, top, _ = R.skills_of(R.merge_items([R.frame_items(eng, f, 0, 0)]), known)
            self.assertEqual(len(top), R.icon_count(f), name)
            self.assertEqual(top[-1]['title'], '【攻前盾】', name)
            self.assertTrue(top[-1]['needs_look'] and any('without a title triangle' in x for x in top[-1]['flags']))
            self.assertIn('第', top[-1]['text'])
            self.assertEqual(top[1]['title'], '【無法控制】', 'the STAT label of the icon is not part of the title')

    def test_a_new_text_with_a_dropped_glyph_is_never_silent(self):
        """Out of sample frames (the first snapshot did not hold them): the OCR drops glyphs with a high line score; no skill may come out as read with no flag
        unless a known text confirms it."""
        eng = R.new_engine()
        known = R.load_known(SEED)
        seen = 0
        for name in ('w2_04.png', 'w6_06.png'):
            f = R.load(self.C / name)
            items = R.frame_items(eng, f, 0, 0)
            phases, top, _ = R.skills_of(R.merge_items([items]), known)
            for sk in top + [x for p in phases for x in p['skills']]:
                if not sk['lines']:
                    continue
                seen += 1
                self.assertTrue(sk['basis'] == 'confirmed_by_known' or sk['needs_look'], (name, sk['title'], sk['text']))
        self.assertGreaterEqual(seen, 2)

    def test_portrait_counts_over_the_recorded_waves(self):
        got = {}
        for path in sorted(self.C.glob('*.png'))[::2]:
            f = R.load(path)
            if f.shape[:2] != (2340, 1080) or R.classify(f)[0] != 'wave_panel':
                continue
            if any(b['expanded'] and abs(b['y'] - 996) <= 10 for b in R.bands(f)):
                got.setdefault(len(R.portraits(f)), []).append(path.name)
        self.assertTrue(set(got) <= {1, 2}, {k: v[:3] for k, v in got.items()})
        self.assertTrue(got.get(2), 'the two-enemy wave shows two portraits on its frames')


if __name__ == '__main__':
    unittest.main()
