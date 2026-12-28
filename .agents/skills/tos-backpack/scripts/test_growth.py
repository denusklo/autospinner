"""Work order 64: growth_read.py (saved frames of 強化合成, game 2026.700) and growth_plan.py. No phone, no taps.

Frames: phone/screenshots/arena-task/run18 of the main folder (e3 skill tab, e4 level tab without 顯示所有, e5 / f1 / f2 / f3
level tab with 顯示所有). OCR replays the committed cache (ocr_cache); the frame tests skip when the archive is absent."""
import itertools
import json
from pathlib import Path
import random
import subprocess
import sys
import unittest

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import growth_plan as gp  # noqa: E402
import growth_read as gr  # noqa: E402
import growth_digits  # noqa: E402
import ocr_cache  # noqa: E402

# work order 106 (issue #74): the folders that this module makes with tempfile.mkdtemp() are removed when it ends
import scratch  # noqa: E402
setUpModule, tearDownModule = scratch.module_fixtures()

RUN18 = next((p for p in (HERE.parents[3] / 'phone/screenshots/arena-task/run18',
                          Path(r'C:\Projects\autospinner\phone\screenshots\arena-task\run18')) if (p / 'e5.png').is_file()), None)
need_frames = unittest.skipUnless(RUN18, 'run18 frames not present')
_reads = {}
ROW_400K = 1057   # the Exp text of the row 400,000 on sun-play/growth-read/06-scroll1.png


def read(name):
    if name not in _reads:
        ocr_cache.install()
        _reads[name] = gr.read_frame(RUN18 / f'{name}.png', gr.screen.engine())
        _reads[name].pop('_crop')
    return _reads[name]


def owned(r):
    return [m['owned'] for m in r['materials']]


@need_frames
class Reader(unittest.TestCase):
    def test_skill_tab_frame(self):
        r = read('e3')
        self.assertEqual((r['tab'], r['show_all']), ('skill', False))
        self.assertEqual((r['exp_to_max'], r['skill_exp_to_max'], r['bonus_percent'], r['fee']), (6_000_000, 14_260, 113, 0))
        t = r['target']
        self.assertEqual((t['attribute'], t['level'], t['max_level'], t['skill_level'], t['max_skill_level']), ('火', 1, 99, 1, 12))
        self.assertIsNone(t['name'])
        values = [(m['value'], m['owned']) for m in r['materials']]
        self.assertEqual(values[:5], [(23_260, 2), (6_000, 3), (6_000, 14), (3_000, 35), (1_500, 21)])
        self.assertIn((200, 380), values)       # three digits; the first OCR read this as 1380
        self.assertIn((1_000, 19), values)
        self.assertEqual(len(values), 9)
        self.assertTrue(any('顯示所有' in w for w in r['warnings']))

    def test_level_tab_with_show_all(self):
        r = read('e5')
        self.assertEqual((r['tab'], r['show_all']), ('level', True))
        self.assertEqual(r['exp_to_max'], 6_000_000)
        rows = {}
        for m in r['materials']:
            rows.setdefault(m['tile'][1], []).append((m['attribute'], m['value'], m['owned']))
        self.assertEqual(rows[0], [('水', 1_000_000, 52), ('火', 1_000_000, 42), ('木', 1_000_000, 46), ('光', 1_000_000, 50), ('暗', 1_000_000, 41)])
        self.assertEqual(rows[2], [('水', 120_000, 180), ('火', 120_000, 146), ('木', 120_000, 108), ('光', 120_000, 139), ('暗', 120_000, 284)])
        self.assertEqual([c for _, _, c in rows[4]], [29, 37, 17, 8, 22])
        self.assertEqual(len(r['materials']), 28)    # the row under the 確定 button has no readable Exp text
        self.assertEqual(len(r['warnings']), 1)               # 顯示所有 on: the list is longer than the screen
        self.assertIn('顯示所有 is on', r['warnings'][0])

    def test_without_show_all_only_the_target_attribute_is_listed(self):
        r = read('e4')
        self.assertFalse(r['show_all'])
        self.assertEqual({m['attribute'] for m in r['materials']}, {'火'})
        self.assertEqual([(m['value'], m['owned']) for m in r['materials']][:5],
                         [(6_000_000, 10), (1_000_000, 42), (900_000, 59), (550_000, 11), (400_000, 15)])

    def test_nine_is_not_read_as_six(self):
        r = read('f1')
        by = {(m['tile'][0], m['tile'][1]): m for m in r['materials']}
        self.assertEqual([by[(c, 2)]['owned'] for c in range(5)], [11, 10, 9, 11, 9])   # the six million row (OCR read 9 as 6)
        self.assertEqual(by[(0, 4)]['value'], 70_000_000)
        self.assertEqual(by[(0, 4)]['owned'], 9)
        self.assertEqual([m['owned'] for m in r['materials'][:5]], [5, 0, 2, 4, 7])

    def test_dimmed_tiles_read_zero_and_scrolled_frames_work(self):
        for name in ('f2', 'f3'):
            r = read(name)
            self.assertTrue(r['materials'])
            self.assertEqual(set(owned(r)), {0}, name)
            self.assertEqual(r['target']['attribute'], '火')
        self.assertEqual({m['attribute'] for m in read('f2')['materials']}, {'木', '光', '暗', '水', '火'})

    def test_an_unreadable_count_is_null_not_a_guess(self):
        r = read('e3')
        nulls = [m for m in r['materials'] if m['owned'] is None]
        self.assertTrue(all(m['owned_read'] is None for m in nulls))
        image = cv2.imread(str(RUN18 / 'e5.png'))
        image[1270:1310, 700:1000] = 0    # a count hidden by something
        self.assertIsNone(gr.read_count(image, gr.CENTERS[3], 1326))

    def test_a_frame_of_another_screen_is_refused(self):
        blank = cv2.imread(str(RUN18 / 'e5.png')) * 0
        with self.assertRaises(gr.NotGrowth):
            gr.read_image(blank, gr.screen.engine(), 'black')
        with self.assertRaises(gr.NotGrowth):
            gr.read_image(blank[:1000], gr.screen.engine(), 'small')

    def test_cli_prints_the_target_and_the_material_list(self):
        run = subprocess.run([sys.executable, str(HERE / 'growth_read.py'), str(RUN18 / 'e3.png')], capture_output=True, timeout=300, env={**__import__('os').environ, 'PYTHONIOENCODING': 'utf-8'})
        out = run.stdout.decode('utf-8')
        self.assertEqual(run.returncode, 0, run.stderr)
        for word in ('技能強化', 'attribute 火', '14260', '+113%', 'value 23,260 owned 2'):
            self.assertIn(word, out)


class Digits(unittest.TestCase):
    def test_a_wide_gap_between_two_digits_and_the_pack_icon(self):
        """Issue #35: on the recorded scroll of the list a 12 was read as 2. Its digits are 8 px apart, the widest gap of all recorded ones; the icon is never nearer than 15 px."""
        inked = lambda g: np.flatnonzero((g > .6 * g.max()).sum(0) >= 2)   # the ink columns as count_digits sees them: the gaps below are exact
        glyph = {digit: template[:, inked(template)[0]:inked(template)[-1] + 1] for digit, template in growth_digits.templates()[:10]}
        icon = np.ones((20, 25), np.float32)
        for gap in range(3, 9):
            for away in range(15, 21):
                image = np.zeros((2340, 1080, 3), np.uint8)
                x, top = gr.CENTERS[0] + 74, 1000 + gr.COUNT_BOX[1] + 4
                for part, space in ((glyph[2], gap), (glyph[1], away), (icon, 0)):   # from the right to the left
                    x -= part.shape[1]
                    image[top:top + part.shape[0], x:x + part.shape[1]] = (part * 200)[:, :, None]
                    x -= space
                with self.subTest(digits=gap, icon=away):
                    self.assertEqual(gr.read_count(image, gr.CENTERS[0], 1000), 12)

    @unittest.skipUnless(RUN18 and (RUN18.parents[1] / 'sun-play/growth-read/06-scroll1.png').is_file(), 'the recorded scroll is not present')
    def test_the_counts_of_a_recorded_row(self):
        image = cv2.imread(str(RUN18.parents[1] / 'sun-play/growth-read/06-scroll1.png'))
        self.assertEqual([gr.read_count(image, x, ROW_400K) for x in gr.CENTERS], [17, 16, 19, 10, 12])

    def test_templates_load_and_a_template_reads_itself(self):
        cells = growth_digits.templates()
        self.assertEqual([d for d, _ in cells][:10], list(range(10)))
        for digit, template in cells[:10]:
            self.assertEqual(growth_digits.classify(template)[0], digit)


class Solve(unittest.TestCase):
    def brute(self, need, kinds):
        """Smallest total >= need, then fewest items, by trying every count combination."""
        best = None
        for counts in itertools.product(*[range(c + 1) for _, c in kinds]):
            total = sum(v * n for (v, _), n in zip(kinds, counts))
            if total >= need:
                key = (total, sum(counts))
                if best is None or key < best:
                    best = key
        return best

    def test_matches_a_brute_force_search(self):
        rng = random.Random(7)
        for _ in range(150):
            kinds = [(rng.choice([10, 20, 30, 50, 70, 100, 130, 200, 450]), rng.randint(1, 4)) for _ in range(rng.randint(1, 4))]
            kinds = list({v: (v, c) for v, c in kinds}.values())
            need = rng.randint(1, 700)
            want = self.brute(need, kinds)
            got = gp.solve(need, kinds)
            if want is None:
                self.assertIsNone(got, (need, kinds))
                continue
            total = sum(v * n for v, n in got.items())
            self.assertEqual((total, sum(got.values())), want, (need, kinds, got))
            self.assertTrue(all(n <= dict(kinds)[v] for v, n in got.items()))

    def test_one_big_item_beats_many_small_ones_when_less_wasteful(self):
        self.assertEqual(gp.solve(1000, [(1000, 1), (600, 5), (300, 5)]), {1000: 1})
        self.assertEqual(gp.solve(1000, [(1050, 1), (600, 5), (400, 1)]), {600: 1, 400: 1})
        self.assertIsNone(gp.solve(5000, [(100, 3)]))


class Plan(unittest.TestCase):
    def tiles(self, rows):
        return [dict(value=v, attribute=a, owned=o) for a, v, o in rows]

    def test_default_reserve_keeps_every_big_material_but_one_six_million_of_the_card_colour(self):
        tiles = self.tiles([('火', 6_000_000, 10), ('水', 6_000_000, 11), ('水', 70_000_000, 6), ('火', 5_000_000, 1), ('火', 1_000_000, 42)])
        r = gp.plan(6_000_000, tiles, 'level', '火')
        self.assertEqual([(s['attribute'], s['value'], s['count']) for s in r['selection']], [('火', 6_000_000, 1)])
        self.assertEqual((r['waste'], r['items'], r['reached']), (0, 1, True))
        # the card is Water: now the Water six million may be used once, Fire stays reserved
        r = gp.plan(6_000_000, tiles, 'level', '水')
        self.assertEqual([(s['attribute'], s['value'], s['count']) for s in r['selection']], [('水', 6_000_000, 1)])
        # more than one six million is never used: 12 million needs the small ones
        r = gp.plan(12_000_000, tiles, 'level', '火')
        self.assertTrue(all(s['value'] < 5_000_000 or (s['value'] == 6_000_000 and s['count'] == 1) for s in r['selection']))
        self.assertFalse(any(s['value'] in (70_000_000, 5_000_000) for s in r['selection']))

    def test_never_uses_a_reserved_material_even_when_the_goal_fails(self):
        tiles = self.tiles([('水', 70_000_000, 6), ('火', 5_000_000, 3), ('火', 1_000, 2)])
        r = gp.plan(6_000_000, tiles, 'level', '火')
        self.assertFalse(r['reached'])
        self.assertEqual(r['selection'], [])
        self.assertEqual(r['shortfall'], 6_000_000 - 2_000)
        self.assertIn('cannot reach', ' '.join(r['warnings']))

    def test_skill_goal_never_uses_the_23260_items_and_reaches_the_target_closely(self):
        tiles = self.tiles([('木', 23_260, 2), ('水', 6_000, 3), ('木', 6_000, 14), ('木', 3_000, 35), ('水', 1_500, 21), ('木', 1_000, 19),
                            ('光', 600, 7), ('水', 400, 7), ('木', 200, 380)])
        r = gp.plan(14_260, tiles, 'skill', '火')
        self.assertTrue(r['reached'])
        self.assertFalse(any(s['value'] == 23_260 for s in r['selection']))
        self.assertEqual(r['waste'], 40)                       # every item is a multiple of 100 or 200: 14,300 is the best
        self.assertEqual(r['total'], sum(s['exp_each'] * s['count'] for s in r['selection']))
        self.assertTrue(all(s['count'] <= s['owned'] for s in r['selection']))

    def test_unreadable_counts_are_never_used_and_the_reserve_file_adds_rules(self):
        tiles = self.tiles([('火', 1_000_000, None), ('水', 1_000_000, 3), ('火', 500_000, 20)])
        r = gp.plan(1_000_000, tiles, 'level', '火')
        self.assertEqual([(s['attribute'], s['value'], s['count']) for s in r['selection']], [('水', 1_000_000, 1)])
        self.assertIn('unreadable', ' '.join(r['warnings']))
        # reserve every Water 1,000,000 and 18 of the 20 Fire 500,000: only two of them are free
        extra = {'tiles': [{'tab': 'level', 'attribute': '水', 'value': 1_000_000, 'count': None},
                           {'tab': 'level', 'attribute': '火', 'value': 500_000, 'count': 18}]}
        r = gp.plan(1_000_000, tiles, 'level', '火', extra)
        self.assertTrue(r['reached'])
        self.assertEqual([(s['value'], s['count']) for s in r['selection']], [(500_000, 2)])

    def test_the_factor_scales_the_tile_values(self):
        tiles = self.tiles([('火', 1_000_000, 10)])
        self.assertEqual(gp.plan(3_000_000, tiles, 'level', '火')['items'], 3)
        self.assertEqual(gp.plan(3_000_000, tiles, 'level', '火', factor=2.0)['items'], 2)

    def test_group_limit_is_reported(self):
        tiles = [dict(value=1_000 + 10 * i, attribute='火', owned=1) for i in range(60)]
        r = gp.plan(sum(t['value'] for t in tiles), tiles, 'level', '火')
        self.assertTrue(r['reached'])
        self.assertTrue(any('50 groups' in w for w in r['warnings']))


@need_frames
class FromFrames(unittest.TestCase):
    def test_plan_from_the_f1_frame_uses_one_six_million_fire(self):
        r = read('f1')
        result = gp.plan(r['exp_to_max'], r['materials'], 'level', r['target']['attribute'])
        self.assertEqual([(s['attribute'], s['value'], s['count']) for s in result['selection']], [('火', 6_000_000, 1)])
        self.assertEqual(result['waste'], 0)
        reserved = [(x['attribute'], x['value'], x['reserved']) for x in result['reserved']]
        self.assertIn(('水', 70_000_000, 9), reserved)
        self.assertIn(('火', 6_000_000, 9), reserved)       # nine of the ten stay

    def test_plan_from_the_skill_frame(self):
        r = read('e3')
        result = gp.plan(r['skill_exp_to_max'], r['materials'], 'skill', r['target']['attribute'])
        self.assertTrue(result['reached'])
        self.assertFalse(any(s['value'] == 23_260 for s in result['selection']))

    def test_cli_refuses_several_frames_and_the_wrong_goal(self):
        tmp = Path(__import__('tempfile').mkdtemp())
        both = tmp / 'both.json'
        both.write_text(json.dumps([read('e3') | {'_x': 0}, read('e5')], default=str), encoding='utf-8')
        self.assertEqual(gp.main([str(both)]), 2)
        one = tmp / 'one.json'
        one.write_text(json.dumps([read('e5')], default=str), encoding='utf-8')
        self.assertEqual(gp.main([str(one), '--goal', 'skill']), 2)
        self.assertEqual(gp.main([str(one), '--json']), 0)


if __name__ == '__main__':
    unittest.main()
