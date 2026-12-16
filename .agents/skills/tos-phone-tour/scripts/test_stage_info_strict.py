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
            code = S.main(['--out', tempfile.mkdtemp(prefix='si-w-'), '--wiki', str(wiki), '--settle', '0', '--max-waves', '1'], device=T.SimDevice(stage))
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
        for path in sorted(self.C.glob('*.png')):
            f = R.load(path)
            if f.shape[:2] != (2340, 1080) or R.classify(f)[0] != 'wave_panel':
                continue
            if any(b['expanded'] and abs(b['y'] - 996) <= 10 for b in R.bands(f)):
                got.setdefault(len(R.portraits(f)), []).append(path.name)
        self.assertTrue(set(got) <= {1, 2}, {k: v[:3] for k, v in got.items()})
        self.assertTrue(got.get(2), 'the two-enemy wave shows two portraits on its frames')


if __name__ == '__main__':
    unittest.main()
