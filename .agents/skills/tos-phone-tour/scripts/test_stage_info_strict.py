"""Work order 92, review round 1: every High and Medium finding as a regression test (the second half of test_stage_info.py, split to keep each file short).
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


class StrictRules(unittest.TestCase):
    """Review 92 round 1: every High and Medium finding as a regression test."""

    # ---- H3: the known text never replaces a different phone text
    SEED = R.load_known(SEED)

    def test_a_sibling_text_is_never_taken_for_the_phone_text(self):
        known = [dict(title='【首消相同種類盾 - 心符石通用】', text='達成首消「指定連擊」條件 ⇒ 會對敵人造成傷害 不能重複首消相同種類', source='wiki:7072')]
        phone = '達成首消「指定連擊」條件 ⇒ 會對敵人造成傷害 需重複首消相同種類'
        self.assertEqual(R.known_text('【首消相同種類盾 - 心符石通用】', phone, known)['status'], 'differs')
        self.assertEqual(R.find_known('【首消不同種類盾-心符石通用】', known)[0], [], 'another title (不同 against 相同) is another skill')

    def test_numbers_with_a_sign_or_a_decimal_point_are_not_folded_away(self):
        for a, b in (('攻擊力提升15倍', '攻擊力提升1.5倍'), ('CD+1', 'CD-1'), ('連擊數>5', '連擊數<5'), ('1/2', '12')):
            self.assertFalse(R.agrees(a, b), (a, b))

    def test_each_kind_of_difference_is_a_difference(self):
        base = '當 HP 低於 30% 時 ⇒ 敵人的攻擊力提升 2 倍 ⇒ 持續 3 回合 左側 ≥5 組 人類 增加 萬'
        known = [dict(title='【測試】', text=base, source='hand:test')]
        for wrong in (base.replace('低於', '高於'), base.replace('增加', '減少'), base.replace('萬', '億'), base.replace('人類', '獸類'), base.replace('左側', '右側'),
                      base.replace('持續', '不會持續'), base.replace('≥', '≤'), base.replace('3 回合', '5 回合'), base.replace('5 組', '三組'), base.replace('敵人', '我方')):
            self.assertEqual(R.known_text('【測試】', wrong, known)['status'], 'differs', wrong)
        self.assertEqual(R.known_text('【測試】', base.replace('提升', '升'), known)['status'], 'differs', 'a substituted or removed character that is not on the drop list')
        self.assertEqual(R.known_text('【測試】', base.replace('敵人', '人'), known)['status'], 'confirmed', 'a dropped 敵 is restored')

    def test_a_title_of_another_colour_is_not_the_known_title(self):
        known = [dict(title='【光符石加護】', text='每回合將光符石添加為加護符石', source='hand:test')]
        self.assertEqual(R.find_known('【水符石加護】', known)[0], [])
        self.assertEqual(R.find_known('【光符石加護】', known)[0][0]['title'], '【光符石加護】')

    def test_only_a_dropped_glyph_of_the_list_is_restored_in_a_title(self):
        known = [dict(title='【防禦盾 50%】', text='每回合最多只能對敵人造成 50% 傷害', source='hand:test')]
        self.assertEqual(R.find_known('【防盾50%】', known)[0][0]['title'], '【防禦盾 50%】')
        self.assertEqual(R.find_known('【防盾40%】', known)[0], [], 'another number')

    def test_the_wiki_is_never_a_source_of_text(self):
        stage = T.demo_stage()
        wiki = Path(tempfile.mkdtemp()) / 'es.json'
        wiki.write_text(json.dumps({'1': dict(title='【一盾】', effect='【一盾】 行1')}, ensure_ascii=False), encoding='utf-8')
        seen = {}

        class Spy(T.FakeReader):
            def __init__(self, known):
                super().__init__(known)
                seen['known'] = list(known)
        real = S.Reader
        S.Reader = Spy
        try:
            code = S.main(['--out', tempfile.mkdtemp(prefix='si-w-'), '--wiki', str(wiki), '--settle', '0'], device=T.SimDevice(stage))
        finally:
            S.Reader = real
        self.assertEqual(code, 0)
        self.assertFalse([e for e in seen['known'] if str(e['source']).startswith('wiki')], 'the wiki is compared with, never taken as text')

    def test_wiki_diff_is_strict_about_a_different_text(self):
        waves = [dict(label='WAVE 1', enemies=[dict(index=1, bars=[dict(bar=None, skills=[dict(title='【乙】', text='達成條件 需重複首消')], phases=[])])])]
        dump = {'1': dict(title='【乙】', effect='達成條件 不能重複首消')}
        path = Path(tempfile.mkdtemp()) / 'es.json'
        path.write_text(json.dumps(dump, ensure_ascii=False), encoding='utf-8')
        md = S.wiki_diff(waves, path)
        self.assertIn('- same: 0', md)
        self.assertIn('- different: 1', md)

    # ---- H4: a text with no known partner is for the eye
    def test_a_new_text_is_unverified_and_needs_a_look(self):
        stage = T.demo_stage()
        w, _, _ = walk(stage)
        for wv in [w.resolve_wave(x) for x in w.waves]:
            for e in wv['enemies']:
                for b in e['bars']:
                    for sk in list(b.get('skills') or []) + [x for ph in b.get('phases') or [] for x in ph['skills']]:
                        self.assertEqual((sk['basis'], sk['confidence'], sk['needs_look']), ('phone_ocr', 'unverified', True))

    def test_a_confirmed_text_is_not_for_the_eye(self):
        sk = dict(title='【一盾】', title_score=0.99, expanded=True, tri_x=100, line_items=[])
        items = [R.Item(doc_y=1, y=1, kind='line', text='首批消除 5 組', score=0.99, edge=False, shot=0, x=148,
                        line=R.Line(1, 148, '首批消除 5 組', '首批消除 5 組', 0.99, '•', [], (148, 1, 300, 30)))]
        sk['line_items'] = items
        out = R.finish_skill(sk, [dict(title='【一盾】', text='首批消除 5 組', source='hand:test')])
        self.assertEqual((out['basis'], out['needs_look']), ('confirmed_by_known', False))

    # ---- M7: the repairs
    def test_repairs_are_narrow(self):
        self.assertEqual(R.repair('只有人類成員的攻擊才能對人造成傷害')[0], '只有人類成員的攻擊才能對敵人造成傷害')
        self.assertEqual(R.repair('機械人形態')[0], '機械人形態')
        self.assertEqual(R.repair('皇后的干擾：里面')[0], '皇后的干擾：里面', 'no converter: a legal 后 stays')
        self.assertEqual(R.repair('否则人承受伤害')[0], '否則敵人承受傷害')

    # ---- M4: the icon check
    def test_a_skill_without_an_icon_is_not_a_false_alarm(self):
        sk = lambda t: dict(title=t)   # noqa: E731
        self.assertEqual(R.icon_flags(3, [], [sk('【首攻 CD1】'), sk('【電擊符石】'), sk('【甲】'), sk('【乙】')]), [])
        self.assertTrue(R.icon_flags(3, [], [sk('【電擊符石】'), sk('【甲】'), sk('【乙】'), sk('【丙】')]), 'a row too many is still a flag')

    # ---- guards
    def test_every_kind_of_input_has_its_own_small_box(self):
        g = S.Guard
        self.assertIsNone(g.tap('wave_panel', 'header', 300, 1555))
        self.assertIsNotNone(g.tap('wave_panel', 'header', 960, 1105), 'the orb at the top right')
        self.assertIsNotNone(g.tap('wave_panel', 'header', 500, 1555), 'a row is tapped at x 300 only')
        self.assertIsNotNone(g.tap('wave_panel', 'overview_in', 1030, 1470), 'the arrow at the right edge is not allowed any more')
        self.assertIsNone(g.tap('wave_panel', 'portrait', 700, 1260))
        self.assertIsNotNone(g.tap('wave_panel', 'portrait', 700, 1400))
        self.assertIsNotNone(g.swipe('wave_panel', 540, 1026, 540, 1010), 'a swipe under 40 px is a tap')

    def test_a_tap_target_must_be_in_the_fresh_frame(self):
        stage = T.demo_stage()
        pilot = S.Pilot(T.SimDevice(stage), tempfile.mkdtemp(prefix='si-p-'), settle=0, gap=0)
        try:
            with self.assertRaises(S.StopWalk) as ctx:
                pilot.tap('header', 300, 1400, 'a point that is no row', expect=S.want_header(1400))
            self.assertEqual(stage.events, [], 'nothing was sent')
            self.assertEqual(ctx.exception.code, S.EXIT_UNKNOWN)
        finally:
            pilot.close()

    def test_an_input_is_checked_on_a_fresh_capture_and_logged_before_it_is_sent(self):
        stage = T.demo_stage()
        order = []
        dev = T.SimDevice(stage)
        real_cap, real_tap = dev.capture, dev.tap
        dev.capture = lambda: (order.append('c'), real_cap())[1]
        dev.tap = lambda x, y: (order.append('T'), real_tap(x, y))[1]
        out = tempfile.mkdtemp(prefix='si-p-')
        pilot = S.Pilot(dev, out, settle=0, gap=0)
        try:
            pilot.tap('header', 300, 1745, 'first', expect=S.want_header(1745))
            pilot.tap('header', 300, 1650, 'second', expect=S.want_header(1650))
        finally:
            pilot.close()
        flat = ''.join(order)
        self.assertRegex(flat, r'^c{2}Tc{2}c{2}Tc{2}$', 'two captures before each input (a fresh stable look) and two after; no capture of an older input is reused')
        log = (Path(out) / 'taps.log').read_text(encoding='utf-8').splitlines()
        self.assertTrue(log[0].startswith('SEND tap 300,1745'), 'the line is written before the input is sent')
        self.assertIn('s old', log[0])

    def test_the_input_before_a_stop_is_in_the_log(self):
        stage = T.demo_stage()
        real_tap = stage.tap

        def tap(x, y):
            real_tap(x, y)
            stage.screen = 'dialog'
        stage.tap = tap
        w, out, code = walk(stage)
        self.assertEqual(code, S.EXIT_UNKNOWN)
        log = (Path(out) / 'taps.log').read_text(encoding='utf-8').splitlines()
        self.assertTrue(log[-2].startswith('SEND tap'), log[-2:])
        self.assertTrue(log[-1].startswith('STOP unknown screen'))

    def test_a_screen_that_is_never_still_ends_the_walk(self):
        stage = T.demo_stage()
        dev = T.SimDevice(stage)
        n = [0]
        real = dev.capture

        def moving():
            n[0] += 1
            f = real().copy()
            f[1100:1500, 100:100 + 60 * (n[0] % 7 + 1)] = 255   # something that moves in the panel
            return f
        dev.capture = moving
        pilot = S.Pilot(dev, tempfile.mkdtemp(prefix='si-p-'), settle=0, gap=0)
        try:
            with self.assertRaises(S.StopWalk) as ctx:
                pilot.look()
            self.assertEqual(ctx.exception.code, S.EXIT_LIMIT)
            self.assertEqual(n[0], 6)
        finally:
            pilot.close()

    def test_a_resumed_run_never_reuses_a_frame_number(self):
        stage = T.demo_stage()
        w1, out, _ = walk(stage, max_waves=2)
        before = {f.name: f.read_bytes() for f in (Path(out) / 'frames').iterdir()}
        w2, _ = T.make_walker(stage, out_dir=out, resume=True)
        try:
            w2.run()
        finally:
            w2.p.close()
        after = {f.name: f.read_bytes() for f in (Path(out) / 'frames').iterdir()}
        for name, data in before.items():
            self.assertEqual(after[name], data, 'a frame of the first run was overwritten or kept: ' + name)
        new = [n for n in after if n not in before]
        self.assertTrue(new and min(new) > max(before), 'new frames are numbered after the old ones')

    # ---- M5: counts
    def test_the_count_of_waves_is_checked_when_given(self):
        for expect, code in ((4, 0), (5, S.EXIT_COUNT)):
            stage = T.demo_stage()
            out = Path(tempfile.mkdtemp(prefix='si-c-'))
            got = S.main(['--out', str(out), '--settle', '0', '--expect-waves', str(expect)], device=T.SimDevice(stage), reader=T.FakeReader())
            self.assertEqual(got, code, expect)
            if code:
                self.assertIn('5 expected', ' '.join(json.loads((out / 'STAGE-INFO.json').read_text(encoding='utf-8'))['walk_flags']))

    def test_a_closed_wave_row_that_cannot_be_read_stops_the_walk(self):
        stage = T.demo_stage()

        class Blind(T.FakeReader):
            def band_label(self, frame, y):
                label = super().band_label(frame, y)
                return '?' if label == 'WAVE 3' else label
        w, out = T.make_walker(stage)
        w.r = Blind()
        try:
            with self.assertRaises(S.StopWalk) as ctx:
                w.run()
            self.assertEqual(ctx.exception.code, S.EXIT_LIMIT)
        finally:
            w.p.close()

    def test_bars_of_many_shapes_are_read_with_their_own_numbers(self):
        def sk(t, n):
            return F.SSkill(t, [f'{t} 行{i}' for i in range(n)], ['•'] * n)

        def stage_of(shape):
            bars = [F.SBar(hp=f'{101 + bi} 兆', skills=[sk(f'【b{bi}s{si}】', n) for si, n in enumerate(ns)]) for bi, ns in enumerate(shape)]
            return F.FakeStage([F.SWave('WAVE 1', [F.SEnemy('甲', '1', bars)])], opened=0)
        for shape in ([[1], [1]], [[1, 3, 1], [1, 3, 3, 1]], [[2, 3, 1], [1, 1, 2, 1], [1, 1, 1, 1]], [[1, 1], [1, 1]], [[2, 2], [3]], [[2, 3], [3, 2, 5]]):
            stage = stage_of(shape)
            w, _, code = walk(stage)
            self.assertEqual(code, 0, shape)
            self.assertEqual(read_back(w), truth_of(stage), shape)
            bars = w.resolve_wave(w.waves[0])['enemies'][0]['bars']
            self.assertEqual([b['hp']['text'] for b in bars], [f'{101 + i} 兆' for i in range(len(shape))], shape)
            self.assertEqual(stage.bad_taps, [])

    def test_the_markdown_marks_a_bar_that_the_walk_flagged(self):
        waves = [dict(label='WAVE 2', enemies=[dict(index=1, flags=[], bars=[dict(bar=2, name='乙', cd='1', hp=dict(text='100 兆', value=1), atk=None, defense=None,
                                                                                  stats_flags=[], flags=['bar 2: no bar row with that number was read; took the open one'], phases=[], skills=[])])])]
        md = S.markdown('x', waves, [])
        self.assertIn('| CHECK |', md)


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
        self.assertFalse((out / 'STAGE-INFO.json').exists(), 'nothing was read from the middle of the list')
        self.assertEqual([e for e in stage.events if e[0] == 'tap'], [])

    def test_a_gap_in_the_wave_numbers_is_exit_6(self):
        code, out = self.main(self.stage(('WAVE 1', 'WAVE 2', 'WAVE 4', 'BOSS')))
        self.assertEqual(code, S.EXIT_COUNT)
        self.assertIn('gap', (out / 'STAGE-INFO.json').read_text(encoding='utf-8'))

    def test_max_waves_is_a_partial_read_and_says_so(self):
        code, out = self.main(self.stage(), '--max-waves', '2')
        self.assertEqual(code, S.EXIT_COUNT)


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
