"""Work order 92, review rounds 2 and 3: the walk counts the wave list itself (top, end, exit 6), the crops, the plain skill line. Split from test_stage_info_strict.py to keep each file short.
No phone. The classes of the stand-in walk need no local files; `RecordedRound2` needs the archive TOS_SHOTS and is skipped without it."""
import json
import os
from pathlib import Path
import tempfile
import unittest

import ocr_cache
ocr_cache.install()

import fake_stage as F  # noqa: E402
import sim_support as T  # noqa: E402
import stage_info as S  # noqa: E402
import stage_reader as R  # noqa: E402
from test_stage_info import HAVE, SEED, SHOTS, read_back, truth_of, walk  # noqa: E402

# work order 106 (issue #74): the folders that this module makes with tempfile.mkdtemp() are removed when it ends
import scratch  # noqa: E402
setUpModule, tearDownModule = scratch.module_fixtures()


class SelfCount(unittest.TestCase):
    """Review 92 round 2, Medium 3 and 4: the walk counts the rows of the wave list itself; it never ends with exit 0 when waves can be missing."""

    @staticmethod
    def stage(labels=('WAVE 1', 'WAVE 2', 'WAVE 3', 'WAVE 4', 'WAVE 5', 'WAVE 6', 'BOSS'), opened=0):
        def sk(t):
            return F.SSkill(t, [f'{t} 行0', f'{t} 行1'], ['•', '⇒'])
        return F.FakeStage([F.SWave(lab, [F.SEnemy(f'e{i}', '1', [F.SBar(skills=[sk(f'【{lab}a】'), sk(f'【{lab}b】')])])]) for i, lab in enumerate(labels)], opened=opened)

    @staticmethod
    def main(stage, *extra):
        out = Path(tempfile.mkdtemp(prefix='si-sc-'))
        code = S.main(['--out', str(out), '--settle', '0', *extra], device=T.SimDevice(stage), reader=T.FakeReader())
        return code, out

    def test_a_full_walk_is_exit_0_and_a_random_row_is_one_row(self):
        stage = self.stage(('WAVE 2', 'WAVE 3', 'WAVE 4', 'WAVE 5', 'WAVE 6', 'BOSS', 'RANDOM'))   # RANDOM sits after BOSS, as on the phone
        code, out = self.main(stage, '--expect-waves', '7')
        self.assertEqual(code, 0)
        data = json.loads((out / 'STAGE-INFO.json').read_text(encoding='utf-8'))
        self.assertEqual([w['label'] for w in data['waves']], ['WAVE 2', 'WAVE 3', 'WAVE 4', 'WAVE 5', 'WAVE 6', 'BOSS', 'RANDOM'])

    def test_no_operator_number_is_needed(self):
        code, out = self.main(self.stage())
        self.assertEqual(code, 0)
        self.assertIn('7 wave row(s) read', ' '.join(json.loads((out / 'STAGE-INFO.json').read_text(encoding='utf-8'))['walk_flags']))

    def test_a_wrong_count_is_exit_6(self):
        code, out = self.main(self.stage(), '--expect-waves', '9')
        self.assertEqual(code, S.EXIT_COUNT)

    def test_start_with_the_open_wave_above_the_view(self):
        stage = self.stage(opened=3)
        stage.outer = 700
        self.assertLess(stage._wave_y()[3], 985, 'the open row is above the panel')
        code, out = self.main(stage)
        self.assertEqual(code, 0)
        data = json.loads((out / 'STAGE-INFO.json').read_text(encoding='utf-8'))
        self.assertEqual([w['label'] for w in data['waves']], ['WAVE 1', 'WAVE 2', 'WAVE 3', 'WAVE 4', 'WAVE 5', 'WAVE 6', 'BOSS'], 'the walk started at the top, not in the middle')
        self.assertEqual(stage.bad_taps, [])

    def _no_outer_scroll(self, stage):
        real = stage.swipe

        def swipe(x1, y1, x2, y2, ms):
            if y1 == 1900:   # the skill list still scrolls; the wave list does not
                real(x1, y1, x2, y2, ms)
            else:
                stage.events.append(('swipe', x1, y1, x2, y2))
        stage.swipe = swipe

    def test_a_swipe_that_does_not_scroll_the_list_never_ends_with_exit_0(self):
        stage = self.stage()
        self._no_outer_scroll(stage)
        code, out = self.main(stage)
        self.assertEqual(code, S.EXIT_COUNT, 'wave 1 is read, the rest is out of reach: not exit 0')
        text = (out / 'STAGE-INFO.json').read_text(encoding='utf-8')
        self.assertIn('BLOCKING', text)
        self.assertIn('end of the wave list is not proven', text)

    def test_no_swipe_that_moves_the_list_and_no_row_at_the_top_reads_nothing(self):
        stage = self.stage(opened=3)
        stage.outer = 700
        self._no_outer_scroll(stage)
        code, out = self.main(stage)
        self.assertEqual(code, S.EXIT_LIMIT)
        data = json.loads((out / 'STAGE-INFO.json').read_text(encoding='utf-8'))   # work order 97: every stop writes the outputs; here there is nothing in them
        self.assertEqual(data['waves'], [], 'nothing was read from the middle of the list')
        self.assertIn('INCOMPLETE', ' '.join(data['blocking']))
        self.assertEqual([e for e in stage.events if e[0] == 'tap'], [])

    def test_skipped_wave_numbers_are_normal_on_a_stage_with_a_random_row(self):
        """Review 92 round 3: recorded lists are WAVE 1, WAVE 3, BOSS, RANDOM / WAVE 1, 6, 7, BOSS, RANDOM / WAVE 1, 3, 4, 5, BOSS, RANDOM. Not a reason for exit 6."""
        for labels in (('WAVE 1', 'WAVE 3', 'BOSS', 'RANDOM'), ('WAVE 1', 'WAVE 6', 'WAVE 7', 'BOSS', 'RANDOM'), ('WAVE 1', 'WAVE 3', 'WAVE 4', 'WAVE 5', 'BOSS', 'RANDOM')):
            code, out = self.main(self.stage(labels), '--expect-waves', str(len(labels)))
            self.assertEqual(code, 0, labels)
            text = (out / 'STAGE-INFO.json').read_text(encoding='utf-8')
            self.assertNotIn('BLOCKING', text)
            self.assertIn('skip some numbers', text)

    def test_the_top_needs_two_swipes_that_move_nothing(self):
        """Review 92 round 3: a swipe from the portrait row that the phone does not take must not pass for the top when a wave is open at y 996 in the middle of the list."""
        stage = self.stage(opened=3)
        stage.outer = 3 * 105   # the open WAVE 4 sits at y 996, three closed rows are above it
        real = stage.swipe

        def swipe(x1, y1, x2, y2, ms):
            if y2 > y1 and y1 in (1290, 1300):   # a swipe down from the portrait row is lost
                stage.events.append(('swipe', x1, y1, x2, y2))
            else:
                real(x1, y1, x2, y2, ms)
        stage.swipe = swipe
        code, out = self.main(stage)
        self.assertEqual(code, 0)
        data = json.loads((out / 'STAGE-INFO.json').read_text(encoding='utf-8'))
        self.assertEqual([w['label'] for w in data['waves']], ['WAVE 1', 'WAVE 2', 'WAVE 3', 'WAVE 4', 'WAVE 5', 'WAVE 6', 'BOSS'])

    def test_the_closing_ornament_is_taken_only_where_it_is(self):
        class Fake:
            def band_label(self, frame, y):
                return '?'
        w, out = T.make_walker(self.stage())
        w.r = Fake()
        real = R.bands
        try:
            for y, want in ((1925, True), (1920, True), (1940, False), (1800, False)):
                R.bands = lambda frame, y=y: [dict(y=y, expanded=True, tap=(300, y + 30))]
                self.assertEqual(w.end_proven(type('S', (), {'frame': None})()), want, y)
        finally:
            R.bands = real
            w.p.close()

    def test_a_row_label_with_a_stray_character_is_still_the_label(self):
        class Eng:
            def __call__(self, image, **kw):
                return [['，WAVE6', 0.9]], None
        r = S.Reader([], engine_factory=Eng)
        import numpy as np
        self.assertEqual(r.band_label(np.zeros((2340, 1080, 3), np.uint8), 1887), 'WAVE 6')

    def test_a_decimal_mark_that_the_ocr_gives_as_a_comma_is_not_folded_away(self):
        self.assertFalse(R.agrees('1,5 倍', '15 倍'))
        self.assertFalse(R.agrees('1·5倍', '15倍'))
        self.assertTrue(R.agrees('提升1,5倍', '提升1.5倍'))

    def test_a_plain_line_left_of_the_triangles_becomes_a_skill_with_a_flag(self):
        mk = lambda kind, y, text, x, shot=0, tri=100: R.Item(doc_y=y, y=y, kind=kind, text=text, score=0.99, edge=False, shot=shot, x=x, tri_x=tri, expanded=True,   # noqa: E731
                                                              line=R.Line(y, x, text, text, 0.99, None, [], (x, y - 20, x + 300, y + 20)) if kind == 'line' else None)
        items = [mk('skill', 100, '【無法控制】', 145), mk('line', 150, '敵人不會被附上狀態。', 146), mk('line', 250, '攻前盾：敵人無視任何傷害', 79), mk('line', 300, '直至第 1 次攻擊。', 79),
                 mk('line', 400, '連鎖龍紋', 79)]
        phases, top, flags = R.skills_of(items, [])
        self.assertEqual([s['title'] for s in top], ['【無法控制】', '【攻前盾】'])
        self.assertEqual([ln['text'] for ln in top[1]['lines']], ['敵人無視任何傷害', '直至第 1 次攻擊。', '連鎖龍紋'], 'a label under a plain skill is taken as its continuation')
        self.assertTrue(top[1]['needs_look'])

    def test_max_waves_is_a_partial_read_and_says_so(self):
        code, out = self.main(self.stage(), '--max-waves', '2')
        self.assertEqual(code, S.EXIT_COUNT)


class HonestPortraitRow(unittest.TestCase):
    """Review 92 round 4, Medium: a wave with more than 3 portraits. The tool does not scroll the row sideways (the measure can be wrong by a pitch, the swipe can fail
    silently). A cut portrait = more enemies than in view: the visible ones are read, the wave gets a flag and a BLOCKING line, exit 6."""

    @staticmethod
    def pool(n):
        def sk(t):
            return F.SSkill(t, [f'{t} 行0'], ['•'])
        return F.FakeStage([F.SWave('RANDOM', [F.SEnemy(f'e{i}', '1', [F.SBar(skills=[sk(f'【p{i}】')])]) for i in range(n)]),
                            F.SWave('BOSS', [F.SEnemy('王', '1', [F.SBar(skills=[sk('【王】')])])])], opened=0)

    def run_main(self, stage):
        out = Path(tempfile.mkdtemp(prefix='si-pr-'))
        code = S.main(['--out', str(out), '--settle', '0'], device=T.SimDevice(stage), reader=T.FakeReader())
        return code, json.loads((out / 'STAGE-INFO.json').read_text(encoding='utf-8')), out

    def test_pools_of_4_5_6_and_9_read_the_visible_enemies_and_end_non_zero(self):
        for n in (4, 5, 6, 9):
            stage = self.pool(n)
            code, data, out = self.run_main(stage)
            self.assertEqual(code, S.EXIT_COUNT, n)
            wave = data['waves'][0]
            self.assertEqual(len(wave['enemies']), 3, f'{n} portraits: the 3 in view are read, the rest is not claimed')
            self.assertTrue(any('NOT read' in f for f in wave['flags']), n)
            self.assertTrue(any('BLOCKING' in f and 'read this wave by hand' in f for f in data['walk_flags']), n)
            self.assertEqual([w['label'] for w in data['waves']], ['RANDOM', 'BOSS'], 'the walk goes on to the next wave')
            for e in stage.events:
                if e[0] == 'swipe':
                    self.assertLess(abs(e[1] - e[3]), abs(e[2] - e[4]), 'no sideways swipe: ' + str(e))
                if e[0] == 'tap':
                    self.assertLessEqual(e[1], 1000, 'no tap on a cut portrait')

    def test_a_pool_that_fits_is_read_in_full_with_exit_0(self):
        code, data, _ = self.run_main(self.pool(3))
        self.assertEqual(code, 0)
        self.assertEqual(len(data['waves'][0]['enemies']), 3)
        self.assertFalse(any('BLOCKING' in f for f in data['walk_flags']))

    def test_the_wave_flag_is_in_needs_look(self):
        code, data, out = self.run_main(self.pool(5))
        self.assertTrue(any('portrait row' in i['what'] for i in data['needs_look'] if i['kind'] == 'wave'))
        self.assertIn('read this wave by hand', (out / 'NEEDS-LOOK.md').read_text(encoding='utf-8'))


class CropsShowTheSkill(unittest.TestCase):
    """Review 92 round 2, Medium 2: every flagged entry carries the path of a crop, and the crop shows THAT skill."""

    def test_every_entry_for_the_eye_has_a_crop_with_its_own_rows(self):
        import cv2
        stage = T.demo_stage()
        out = Path(tempfile.mkdtemp(prefix='si-cr-'))
        self.assertEqual(S.main(['--out', str(out), '--settle', '0', '--expect-waves', '4'], device=T.SimDevice(stage), reader=T.FakeReader()), 0)
        data = json.loads((out / 'STAGE-INFO.json').read_text(encoding='utf-8'))
        look = [i for i in data['needs_look'] if i['kind'] == 'skill']
        self.assertGreaterEqual(len(look), 10)
        self.assertTrue(all(i.get('crop') for i in look), 'every entry of the list names its crop')
        md = (out / 'NEEDS-LOOK.md').read_text(encoding='utf-8')
        self.assertEqual(md.count('(crop '), len([i for i in data['needs_look'] if i.get('crop')]))
        seen = {}
        for w in data['waves']:
            for e in w['enemies']:
                for b in e['bars']:
                    for sk in list(b.get('skills') or []) + [x for ph in b.get('phases') or [] for x in ph['skills']]:
                        self.assertTrue(sk['crop'] and (out / sk['crop']).is_file(), sk['title'])
                        crop = cv2.imread(str(out / sk['crop']))
                        parts = []
                        for r in sk['regions']:
                            frame = cv2.imread(str(out / 'frames' / b['frames'][r['shot']]))
                            parts.append(frame[r['y1']:r['y2'], 40:1040])
                            heads = [h for h in R.headers(frame) if r['y1'] <= h['y'] <= r['y2']]
                            seen.setdefault(sk['title'], []).append(bool(heads))
                        self.assertEqual(crop.shape[0], sum(p.shape[0] for p in parts), 'the crop is cut from the views of the skill')
                        self.assertTrue((crop[:parts[0].shape[0]] == parts[0]).all())
        # a skill low in a long list: its title row is in the crop (round 2: it was not, the crop was always the first view of the bar)
        for title in ('【三禁】', '【乙3】', '【王2】', '【王3】'):
            self.assertTrue(any(seen[title]), title + ': a skill row (triangle and title) is inside the crop')


if __name__ == '__main__':
    unittest.main()
