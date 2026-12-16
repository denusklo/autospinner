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

    def test_icons_equal_closed_skill_rows_on_every_recorded_frame_with_a_complete_list(self):
        """Every recorded frame (relic9, diva) whose skill list is complete in view with all rows closed: the number of icons equals the number of rows. The one
        exception is a row that has no triangle (a plain text line with an icon: relic9/S1 boss 攻前盾), where the icon count is the better number."""
        import glob
        n = same = 0
        odd = []
        for pat in ('relic9/C/*.png', 'relic9/S*/*.png', 'relic9/*.png'):
            for path in sorted(glob.glob(str(SHOTS / pat)))[::2]:   # every second frame: time
                f = R.load(path)
                if f.shape[:2] != (2340, 1080) or R.classify(f)[0] != 'wave_panel':
                    continue
                if not any(b['expanded'] and abs(b['y'] - 996) <= 10 for b in R.bands(f)):
                    continue
                hs = [h for h in R.headers(f) if h['kind'] == 'skill' and 1530 <= h['y'] <= 1940]
                if not hs or any(h['expanded'] for h in hs) or hs[-1]['y'] > 1830 or hs[0]['y'] > 1580:
                    continue
                n += 1
                c = R.icon_count(f)
                if c == len(hs):
                    same += 1
                else:
                    odd.append((Path(path).parent.name + '/' + Path(path).name, len(hs), c))
        self.assertGreaterEqual(n, 10)
        self.assertTrue(all(name.startswith('S1/') for name, _, _ in odd), odd)
        self.assertGreaterEqual(same / n, 0.85)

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
