"""Work order 92: tests of stage_reader.py and stage_info.py. No phone.

Part 1 (always): the walker on `fake_stage.FakeStage` (a model of the 關卡資訊 panel with the pixel structure of the recorded frames): the walk order, every wave
and enemy and bar and skill, the guards (an unknown screen, a dialog in the middle, the team tab), the limits, resume, the outputs, and the rule of the known text.
Part 2 (needs the local archive TOS_SHOTS, else skipped): the same code on the RECORDED frames of 2026-12-15/16: screen tests, refusal of every non-panel screen, the
structure of the panel, the stitched reading of a wave, and the OCR of 26 recorded skill texts against the hand reading (the exact-match rate and every miss are printed).
"""
import json
import os
from pathlib import Path
import tempfile
import unittest

import cv2
import numpy as np

import ocr_cache
ocr_cache.install()

import fake_stage as F  # noqa: E402
import sim_support as T  # noqa: E402
import stage_info as S  # noqa: E402
import stage_reader as R  # noqa: E402

# work order 106 (issue #74): the folders that this module makes with tempfile.mkdtemp() are removed when it ends
import scratch  # noqa: E402
setUpModule, tearDownModule = scratch.module_fixtures()

ROOT = Path(__file__).resolve().parents[4]
SHOTS = Path(os.environ.get('TOS_SHOTS') or ROOT / 'phone/screenshots')
SEED = Path(__file__).resolve().parent / 'stage_skills.json'
HAVE = (SHOTS / 'relic9/p05.png').is_file() and (SHOTS / 'diva/hl/d00.png').is_file()


def say(text):
    print(text.encode('ascii', 'backslashreplace').decode('ascii'))


def walk(stage, **kw):
    w, out = T.make_walker(stage, **kw)
    code = 0
    try:
        w.run()
    except S.StopWalk as stop:
        code = stop.code
        w.save_progress()
    finally:
        w.p.close()
    return w, out, code


def truth_of(stage):
    return [(label, name, bi, title, lines) for label, name, bi, title, lines in stage.truth()]


def read_back(walker):
    rows = []
    for wv in [walker.resolve_wave(x) for x in walker.waves]:
        for e in wv['enemies']:
            for b in e['bars']:
                sk = list(b.get('skills') or []) + [s for ph in b.get('phases') or [] for s in ph['skills']]
                for s in sk:
                    rows.append((wv['label'], b['name'], (b['bar'] or 1) - 1, s['title'], [ln['text'] for ln in s['lines']]))
    return rows


class SimWalk(unittest.TestCase):
    def test_every_wave_enemy_bar_and_skill_is_read(self):
        stage = T.demo_stage()
        w, out, code = walk(stage)
        self.assertEqual(code, 0)
        self.assertEqual(read_back(w), truth_of(stage))
        self.assertEqual(stage.bad_taps, [])
        self.assertEqual([x['label'] for x in w.waves], ['WAVE 1', 'WAVE 2', 'WAVE 3', 'BOSS'])
        self.assertEqual([len(x['enemies']) for x in w.waves], [1, 1, 2, 1])
        self.assertEqual(len(w.waves[1]['enemies'][0]['bars']), 2, 'a bar row per 階段')

    def test_numbers_come_from_the_right_bar(self):
        stage = T.demo_stage()
        w, _, _ = walk(stage)
        bars = [w.resolve_wave(x)['enemies'][0]['bars'] for x in w.waves][1]
        self.assertEqual([b['hp']['text'] for b in bars], ['327 兆', '363 兆'])
        self.assertEqual(bars[0]['phases'][0]['note'], '每回合敵人發動攻擊時扣除生命力')

    def test_the_walk_taps_the_lowest_closed_row_first(self):
        stage = T.demo_stage()
        walk(stage, max_waves=1)
        taps = [e for e in stage.events if e[0] == 'tap']
        self.assertEqual([t[2] for t in taps[:3]], [1745, 1650, 1555], 'rows open from the bottom up: the rows above do not move')
        self.assertTrue(all(t[1] == 300 for t in taps[:3]))

    def test_all_inputs_stay_inside_the_panel(self):
        stage = T.demo_stage()
        walk(stage)
        for e in stage.events:
            pts = [(e[1], e[2])] + ([(e[3], e[4])] if e[0] == 'swipe' else [])
            for x, y in pts:
                self.assertTrue(60 <= x <= 1000 and 1000 <= y <= 1945, (e, 'outside the panel: the 確定 button (886,2232) and the arrow at x 1030 are out of reach'))

    def test_start_on_the_team_tab_taps_the_tab_first(self):
        stage = T.demo_stage()
        stage.screen = 'team_tab'
        w, _, code = walk(stage, max_waves=1)
        self.assertEqual(code, 0)
        self.assertEqual(stage.events[0][:2], ('tap', 800))
        self.assertEqual(stage.events[0][2], 945)

    def test_an_unknown_screen_at_the_start_sends_nothing(self):
        for screen in ('levels', 'dialog'):
            stage = T.demo_stage()
            stage.screen = screen
            w, out, code = walk(stage)
            self.assertEqual(code, S.EXIT_UNKNOWN, screen)
            self.assertEqual(stage.events, [], 'no tap and no swipe on ' + screen)
            self.assertIn('STOP unknown screen', (Path(out) / 'taps.log').read_text(encoding='utf-8'))

    def test_a_dialog_in_the_middle_stops_before_the_next_input(self):
        stage = T.demo_stage()
        real_tap = stage.tap
        count = [0]

        def tap(x, y):
            count[0] += 1
            real_tap(x, y)
            if count[0] == 5:
                stage.screen = 'dialog'   # for example a refill offer
        stage.tap = tap
        w, out, code = walk(stage)
        self.assertEqual(code, S.EXIT_UNKNOWN)
        self.assertEqual(len([e for e in stage.events if e[0] == 'tap']), 5, 'no input after the dialog showed')
        self.assertEqual(stage.bad_taps, [])

    def test_action_limit_ends_the_walk(self):
        w, out, code = walk(T.demo_stage(), max_actions=10)
        self.assertEqual(code, S.EXIT_LIMIT)

    def test_resume_does_not_read_a_wave_twice(self):
        stage = T.demo_stage()
        w1, out, code = walk(stage, max_waves=2)
        self.assertEqual([x['label'] for x in w1.waves], ['WAVE 1', 'WAVE 2'])
        n_before = len(stage.events)
        w2, _ = T.make_walker(stage, out_dir=out, resume=True)
        w2.run()
        self.assertEqual([x['label'] for x in w2.waves], ['WAVE 1', 'WAVE 2', 'WAVE 3', 'BOSS'])
        self.assertEqual(read_back(w2), truth_of(stage))
        self.assertGreater(len(stage.events), n_before)

    def test_outputs_are_written(self):
        stage = T.demo_stage()
        w, out, _ = walk(stage)
        waves = [w.resolve_wave(x) for x in w.waves]
        look = S.write_outputs(out, '測試關卡', waves, w.flags)
        for name in ('STAGE-INFO.json', 'STAGE-INFO.md', 'NEEDS-LOOK.md'):
            self.assertTrue((Path(out) / name).is_file(), name)
        data = json.loads((Path(out) / 'STAGE-INFO.json').read_text(encoding='utf-8'))
        bar = data['waves'][1]['enemies'][0]['bars'][0]
        sk = bar['skills'][0]   # work order 97: the skills of a bar are the `skills` of the bar
        for key in ('title', 'text', 'source', 'confidence', 'basis', 'lines', 'flags'):
            self.assertIn(key, sk)
        self.assertEqual(sk['source'], 'phone')
        md = (Path(out) / 'STAGE-INFO.md').read_text(encoding='utf-8')
        self.assertIn('| WAVE 2 |', md)
        self.assertTrue(look and all('text not verified' in i['what'] for i in look), 'no known text: every skill is for the eye (round 2)')


class Cli(unittest.TestCase):
    def test_main_walks_and_writes_the_outputs(self):
        stage = T.demo_stage()
        out = Path(tempfile.mkdtemp(prefix='si-cli-'))
        code = S.main(['--out', str(out), '--stage', 'demo', '--settle', '0'], device=T.SimDevice(stage), reader=T.FakeReader())
        self.assertEqual(code, 0)
        data = json.loads((out / 'STAGE-INFO.json').read_text(encoding='utf-8'))
        self.assertEqual(data['stage'], 'demo')
        self.assertEqual([w['label'] for w in data['waves']], ['WAVE 1', 'WAVE 2', 'WAVE 3', 'BOSS'])
        log = (out / 'taps.log').read_text(encoding='utf-8').splitlines()
        self.assertTrue(any(ln.startswith('300,1745 | wave_panel header') for ln in log), 'every input is logged with the screen it was made on, like the operator taps.log')

    def test_main_stops_with_exit_3_on_a_dialog(self):
        stage = T.demo_stage()
        stage.screen = 'dialog'
        out = Path(tempfile.mkdtemp(prefix='si-cli-'))
        self.assertEqual(S.main(['--out', str(out), '--settle', '0'], device=T.SimDevice(stage), reader=T.FakeReader()), S.EXIT_UNKNOWN)
        self.assertEqual(stage.events, [])


class WikiDiff(unittest.TestCase):
    def waves(self):
        sk = lambda t, x: dict(title=t, text=x)   # noqa: E731
        return [dict(label='WAVE 1', enemies=[dict(index=1, bars=[dict(bar=None, hp=dict(text='2.59兆', value=2590000000000), atk=dict(text='276,535', value=276535),
                                                                       defense=dict(text='6,000,000', value=6000000),
                                                                       skills=[sk('【甲盾】', '首批消除 5 組'), sk('【乙律】', '進場時 全部轉為火'), sk('【只在手機】', '新的技能')], phases=[])])])]

    def test_stage_file_reports_added_missing_different_and_numbers(self):
        wiki = dict(waves=[dict(label='WAVE 1', enemies=[dict(name='甲', bars=[dict(hp='2.6兆', atk=276535, **{'def': 6000000}, skills=[
            dict(title='【甲盾】', text='首批消除 5 組'), dict(title='【乙律】', text='進場時 全部轉為水'), dict(title='【只在wiki】', text='x')])])]),
            dict(label='WAVE 2', enemies=[])])
        path = Path(tempfile.mkdtemp()) / 'stage.json'
        path.write_text(json.dumps(wiki, ensure_ascii=False), encoding='utf-8')
        md = S.wiki_diff(self.waves(), path)
        self.assertIn('- same: 1', md)
        self.assertIn('hp phone 2.59兆 / wiki 2.6兆', md, 'a different number')
        self.assertIn('【乙律】: phone', md)
        self.assertIn('【只在手機】 (not on the wiki)', md)
        self.assertIn('【只在wiki】 (on the wiki, not read on the phone)', md)
        self.assertIn('WAVE 2: the wave is on the wiki, not on the phone', md)

    def test_skill_dump_reports_same_different_and_added(self):
        dump = {'1': dict(title='【甲盾】', effect='首批消除 5 組'), '2': dict(title='【乙律】', effect='進場時 全部轉為水')}
        path = Path(tempfile.mkdtemp()) / 'es.json'
        path.write_text(json.dumps(dump, ensure_ascii=False), encoding='utf-8')
        md = S.wiki_diff(self.waves(), path)
        self.assertIn('- same: 1', md)
        self.assertIn('【乙律】: phone', md)
        self.assertIn('【只在手機】 (not in the wiki dump)', md)


class Guards(unittest.TestCase):
    def test_panel_taps(self):
        g = S.Guard
        self.assertIsNone(g.tap('wave_panel', 'header', 300, 1555))
        self.assertIsNone(g.tap('wave_panel', 'band', 300, 1465))
        self.assertIsNotNone(g.tap('wave_panel', 'header', 886, 2232), '確定 is never allowed')
        self.assertIsNotNone(g.tap('wave_panel', 'header', 1030, 1470), 'the arrow at the right edge is not a header')
        self.assertIsNotNone(g.tap('wave_panel', 'header', 540, 940), 'the tabs are not a header')
        self.assertIsNotNone(g.tap('wave_panel', 'header', 540, 2170), 'the BATTLE bar')
        self.assertIsNotNone(g.tap('wave_panel', 'purchase', 300, 1555), 'an unknown kind')

    def test_other_screens(self):
        g = S.Guard
        self.assertIsNone(g.tap('team_tab', 'tab_info', 800, 945))
        self.assertIsNotNone(g.tap('team_tab', 'header', 300, 1555))
        self.assertIsNone(g.tap('overview', 'overview_out', 30, 1470))
        self.assertIsNotNone(g.tap('overview', 'header', 300, 1555))
        for screen in ('unknown', 'levels', 'dialog', 'refill', 'battle', ''):
            self.assertIsNotNone(g.tap(screen, 'header', 300, 1555), screen)
            self.assertIsNotNone(g.tap(screen, 'tab_info', 800, 945), screen)

    def test_swipes(self):
        g = S.Guard
        self.assertIsNone(g.swipe('wave_panel', 540, 1900, 540, 1500))
        self.assertIsNotNone(g.swipe('wave_panel', 540, 2100, 540, 1500))
        self.assertIsNotNone(g.swipe('unknown', 540, 1900, 540, 1500))

    def test_the_walk_only_uses_the_allowed_kinds_of_tap(self):
        import re
        src = (Path(__file__).resolve().parent / 'stage_info.py').read_text(encoding='utf-8')
        kinds = set(re.findall(r"\.tap\('(\w+)'", src))
        self.assertTrue(kinds <= {'band', 'header', 'portrait', 'tab_info', 'overview_out', 'overview_in'}, kinds)
        # work order 98: both leave through `Pilot._deliver` (one place, logs INPUT UNCERTAIN when adb fails), called only by Pilot.tap and Pilot.swipe after the guard
        self.assertEqual(len(re.findall(r'getattr\(self\.dev, name\)\(', src)), 1, 'one place sends an input: Pilot._deliver')
        self.assertEqual(len(re.findall(r"self\._deliver\('tap'", src)), 1, 'one place sends a tap: Pilot.tap, after the guard')
        self.assertEqual(len(re.findall(r"self\._deliver\('swipe'", src)), 1, 'one place sends a swipe: Pilot.swipe, after the guard')
        self.assertEqual(len(re.findall(r'\.dev\.(tap|swipe)\(', src)), 0)


class Rules(unittest.TestCase):
    KNOWN = [dict(title='【全消光盾】', text='首批消除場上所有光符石 ⇒ 才能對敵人造成攻擊傷害 ⇒ 否則敵人承受傷害變為 1 (需消除光符石)', source='hand:test'),
             dict(title='【首消 18 粒數盾 - 反擊】', text='首批消除 18 粒符石 ⇒ 才能對敵人造成傷害', source='hand:test'),
             dict(title='【深淵滅 - 進場 300%】', text='進場時，深淵滅為 300%', source='hand:test')]

    def test_known_text_is_taken_only_when_the_phone_agrees(self):
        same = '• 首批消除場上所有光符石 ⇒ 才能對敵人造成攻擊傷害 ⇒ 否則敵人承受傷害變為1 (需消除光符石)'
        got = R.known_text('【全消光盾】', same, self.KNOWN)
        self.assertEqual(got['status'], 'confirmed')
        self.assertEqual(got['text'], self.KNOWN[0]['text'])
        odd = '首批消除場上所有暗符石 ⇒ 敵人會回復全部生命力 並且反擊三次'
        got = R.known_text('【全消光盾】', odd, self.KNOWN)
        self.assertEqual(got['status'], 'differs')
        self.assertEqual(got['text'], odd, 'the phone text stays')
        self.assertEqual(got['known'][0]['text'], self.KNOWN[0]['text'])

    def test_a_dropped_rare_glyph_is_confirmed_by_a_known_text_not_guessed(self):
        known = R.load_known(SEED)
        phone = '• 敵人受到 20 次 暗性傷害後 ⇒ 才能對其造成傷害 ⇒ 否則敵人承受傷害變為1'   # the OCR never emits 屬
        got = R.known_text('【20次受擊護盾-暗】', phone, known)
        self.assertEqual(got['status'], 'confirmed')
        self.assertIn('暗屬性', got['text'])
        self.assertEqual(R.known_text('【20次受擊護盾-暗】', phone.replace('20', '30'), known)['status'], 'differs', 'another number is never confirmed')

    def test_numbers_must_match_title_and_text(self):
        self.assertEqual(R.find_known('【首消 23 粒數盾 - 反擊】', self.KNOWN)[0], [], 'another number is another skill')
        self.assertEqual(R.find_known('【首消 18 粒數盾-反擊】', self.KNOWN)[0][0]['title'], '【首消 18 粒數盾 - 反擊】')
        got = R.known_text('【深淵滅 - 進場 300%】', '進場時，深淵滅為 100%', self.KNOWN)
        self.assertEqual(got['status'], 'differs', 'the text has another number: never taken from the list')
        got = R.known_text('【全消光盾】', self.KNOWN[0]['text'].replace('光', '暗'), self.KNOWN)
        self.assertEqual(got['status'], 'differs', 'another rune colour is another skill')

    def test_no_title_no_known_text(self):
        got = R.known_text('【全新技能】', '什麼都不知道', self.KNOWN)
        self.assertEqual(got['status'], 'none')
        self.assertEqual(got['text'], '什麼都不知道')

    def test_repairs_are_named(self):
        text, fixes = R.repair('才能對人造成攻擎傷害，否则人承受傷害')
        self.assertEqual(text, '才能對敵人造成攻擊傷害，否則敵人承受傷害')
        self.assertTrue({'擎->擊', '人->敵人', '则->則'} <= set(fixes))
        self.assertEqual(R.repair('敵人不會被附上狀態。'), ('敵人不會被附上狀態。', []))

    def test_numbers_of_two_captures_must_agree(self):
        a = dict(name='甲', cd='1', hp=dict(text='2.59兆', value=2590000000000), atk=dict(text='276,535', value=276535), defense=dict(text='6,000,000', value=6000000))
        b = dict(a)
        merged, bad = R.stats_agree([a, b])
        self.assertEqual(bad, [])
        self.assertEqual(merged['atk']['value'], 276535)
        c = dict(a, atk=dict(text='276,585', value=276585))
        merged, bad = R.stats_agree([a, c])
        self.assertIsNone(merged['atk'])
        self.assertTrue(any('atk' in x and 'disagree' in x for x in bad))
        merged, bad = R.stats_agree([a])
        self.assertTrue(all('read once' in x for x in bad))

    def test_number_parser(self):
        self.assertEqual(R.parse_number('2.59 兆'), 2590000000000)
        self.assertEqual(R.parse_number('9800億'), 980000000000)
        self.assertEqual(R.parse_number('276,535'), 276535)
        self.assertIsNone(R.parse_number('CD 1'))

    def test_needs_look_collects_what_the_eye_must_see(self):
        waves = [dict(label='WAVE 1', flags=['x'], enemies=[dict(index=1, flags=[], bars=[dict(
            bar=None, frames=['001.png'], sticky_frames=['001.png'], flags=['frame 3: the scroll could not be measured'], stats_flags=['atk: read once'],
            phases=[], skills=[dict(title='【甲】', needs_look=True, flags=['1 line(s) only half in view (box edge)', 'differs_from_known']),
                               dict(title='【乙】', needs_look=False, flags=[])])])])]
        what = [i['what'] for i in S.needs_look(waves)]
        self.assertIn('numbers: atk: read once', what)
        self.assertTrue(any('【甲】' in x and 'half in view' in x and 'differs_from_known' in x for x in what), 'a skill that differs from a known text is for the eye too')
        self.assertFalse(any('【乙】' in x for x in what))


@unittest.skipUnless(HAVE, 'local screenshot archive not present (set TOS_SHOTS)')
class RecordedFrames(unittest.TestCase):
    P = SHOTS / 'relic9'
    D = SHOTS / 'diva' / 'hl'

    def test_screens_of_the_recorded_frames(self):
        want = {self.P / 'p03.png': 'wave_panel', self.P / 'p05.png': 'wave_panel', self.P / 'p14.png': 'wave_panel', self.P / 'w2_02.png': 'wave_panel',
                self.P / 'w2_04.png': 'wave_panel', self.D / 'd00.png': 'wave_panel', self.D / 'c02.png': 'wave_panel', self.D / 'b06.png': 'wave_panel',
                self.P / 'p02.png': 'team_tab', self.P / 'p10.png': 'overview'}
        for path, screen in want.items():
            self.assertEqual(R.classify(R.load(path))[0], screen, path.name)

    def test_every_other_screen_refuses_a_tap(self):
        others = [self.P / f for f in ('p00.png', 'p01.png', 's1a.png', 's1b.png', 's1d.png', 's2d.png', 's7a.png')] + [self.D / f for f in ('z01.png', 'a01.png', 'a02.png', 'x05.png', 'L1.png', 'a04.png')]
        others = [p for p in others if p.is_file()]
        self.assertGreaterEqual(len(others), 9)
        for path in others:
            frame = R.load(path)
            if frame.shape[:2] != (2340, 1080):
                continue
            screen, _ = R.classify(frame)
            self.assertEqual(screen, 'unknown', path.name)
            dev = ReplayDevice([frame])
            pilot = S.Pilot(dev, tempfile.mkdtemp(prefix='si-'), settle=0)
            with self.assertRaises(S.StopWalk) as ctx:
                pilot.tap('header', 300, 1555, 'test')
            self.assertEqual(ctx.exception.code, S.EXIT_UNKNOWN)
            self.assertEqual(dev.sent, [], 'nothing was sent on ' + path.name)
            _, _, action = S.describe_next(frame)
            self.assertTrue(action.startswith('STOP'), action)

    def test_a_dimmed_panel_is_not_the_panel(self):
        frame = R.load(self.P / 'p05.png')
        dim = (frame * 0.5).astype(np.uint8)
        self.assertEqual(R.classify(dim)[0], 'unknown', 'a dialog dims the whole screen')

    def test_structure_of_the_recorded_panel(self):
        f = R.load(self.P / 'p03.png')
        self.assertEqual([(b['y'], b['expanded']) for b in R.bands(f)], [(996, True)])
        self.assertEqual([(h['y'], h['kind'], h['expanded']) for h in R.headers(f)], [(1555, 'skill', False), (1650, 'skill', False), (1744, 'skill', False)])
        f = R.load(self.P / 'p14.png')
        self.assertEqual([b['expanded'] for b in R.bands(f)], [False] * 5)
        f = R.load(self.P / 'w2_02.png')
        self.assertEqual([h['kind'] for h in R.headers(f)], ['phase', 'phase'])
        f = R.load(self.D / 'd00.png')
        self.assertEqual([q['selected'] for q in R.portraits(f)], [True, False], 'two enemies, the first one is selected')
        f = R.load(self.D / 'c02.png')
        self.assertEqual(len(R.portraits(f)), 4, 'three portraits and the next one at the edge of the row')
        self.assertTrue(R.portraits(f)[-1]['cut'])
        f = R.load(self.D / 'b05.png')
        self.assertEqual([(h['kind'], h['x']) for h in R.headers(f)][:3], [('skill', 169)] * 3, 'the skills of a bar sit one level deeper')

    def test_the_scroll_is_measured_and_equal_frames_are_found(self):
        a, b = R.load(self.P / 'p05.png'), R.load(self.P / 'p06.png')
        self.assertEqual(R.shift(a, b), 230)
        self.assertTrue(R.view_equal(R.load(self.P / 'p08.png'), R.load(self.P / 'p09.png'), R.INNER), 'two equal captures end the list')
        self.assertFalse(R.view_equal(a, b, R.INNER))

    def test_dry_mode_names_the_first_input(self):
        screen, _, action = S.describe_next(R.load(self.P / 'p03.png'))
        self.assertEqual(screen, 'wave_panel')
        self.assertIn('tap skill row at 300,1744', action)
        self.assertIn('lowest closed row of 3', action)
        screen, _, action = S.describe_next(R.load(self.P / 'p02.png'))
        self.assertIn('tap tab 關卡資訊 at 800,945', action)
        _, _, action = S.describe_next(R.load(self.P / 'p05.png'))
        self.assertTrue(action.startswith('swipe') or action.startswith('tap skill row'), action)

    def test_stitched_reading_of_wave_one(self):
        eng = R.new_engine()
        known = R.load_known(SEED)
        shots = [(R.load(self.P / 'p05.png'), 0), (R.load(self.P / 'p06.png'), 230), (R.load(self.P / 'p08.png'), 282)]
        per = [R.frame_items(eng, fr, k, off) for k, (fr, off) in enumerate(shots)]
        phases, top, flags = R.skills_of(R.merge_items(per), known)
        self.assertEqual(phases, [])
        self.assertEqual([s['title'] for s in top], ['【十字限盾(≥2組)】', '【火之佑律】', '【消火禁咒】'])
        want = R.norm('以【十】形首批消除 ≥2 組 5 粒符石 ⇒ 才能對敵人造成傷害 ⇒ 否則敵人承受傷害變為 1')
        self.assertEqual(R.norm(top[0]['text']), want)
        self.assertEqual(R.norm(top[1]['text']), R.norm('進場時、每回合結束時及每次發動主動技能 ⇒ 所有被移除及引爆的符石 ⇒ 以火符石代替'))
        self.assertEqual([s['source'] for s in top], ['phone'] * 3)
        st = R.parse_sticky(R.ocr_panel(eng, shots[0][0]))
        self.assertEqual((st['cd'], st['hp']['value'], st['atk']['value'], st['defense']['value']), ('2', 2590000000000, 276535, 6000000))

    def test_ocr_of_recorded_skill_texts_against_the_hand_reading(self):
        rows = accuracy_rows()
        self.assertGreaterEqual(len(rows), 20, 'at least 20 recorded skill texts')
        exact = [r for r in rows if r['exact']]
        for r in rows:
            if not r['exact']:
                say(f'MISS {r["frame"]} {r["title"]}\n   phone: {r["phone"]}\n   hand : {r["hand"]}')
        say(f'OCR of {len(rows)} recorded skill texts (single frames, repairs on, no known text): exact {len(exact)} ({100 * len(exact) / len(rows):.0f} %)')
        self.assertGreaterEqual(len(exact) / len(rows), 0.85)
        # with the known-text rule (leave one out: the entry that is under test is not in the list) the misses of a dropped rare glyph are confirmed by ANOTHER source
        for r in rows:
            self.assertGreaterEqual(r['similarity'], 0.85, r['title'] + ': a text that differs this much must be marked, not taken')


class ReplayDevice:
    def __init__(self, frames):
        self.frames, self.i, self.sent = frames, 0, []

    def capture(self):
        f = self.frames[min(self.i, len(self.frames) - 1)]
        self.i += 1
        return f

    def tap(self, x, y):
        self.sent.append(('tap', x, y))

    def swipe(self, *a):
        self.sent.append(('swipe',) + a)


def accuracy_rows():
    """Every skill text that one recorded frame shows in full (title row, all text rows, the next row after it), read by the real pipeline, against the hand reading
    (the `hand:diva` entries of the seed: the operator's transcription of 2026-12-15). Plus the three skills of relic9 wave 1, stitched from three frames and compared with
    the text as read by eye on the frames (builder, 2026-12-16)."""
    eng = R.new_engine()
    hand = [e for e in R.load_known(SEED) if e['source'].startswith('hand:diva')]
    eye = [dict(title='【十字限盾(≥2組)】', text='• 以【十】形首批消除 ≥2 組 5 粒符石 ⇒ 才能對敵人造成傷害 ⇒ 否則敵人承受傷害變為 1', source='eye:relic9/p05'),
           dict(title='【火之佑律】', text='• 進場時、每回合結束時及每次發動主動技能 ⇒ 所有被移除及引爆的符石 ⇒ 以火符石代替', source='eye:relic9/p06'),
           dict(title='【消火禁咒】', text='無法消除火符石。', source='eye:relic9/p14')]

    def hand_for(title, pool):
        return [e for e in pool if R.digits(R._title_core(e['title'])) == R.digits(R._title_core(title)) and R.similarity(R._title_core(e['title']), R._title_core(title)) >= 0.8]
    rows = []
    for rel in ACCURACY_FRAMES:
        path = SHOTS / rel
        frame = R.load(path)
        items = R.frame_items(eng, frame, 0, 0)
        for i, it in enumerate(items):
            if it.kind != 'skill' or it.edge or not it.expanded:
                continue
            j, lines = i + 1, []
            while j < len(items) and items[j].kind == 'line':
                lines.append(items[j])
                j += 1
            if not lines or j >= len(items) or any(ln.edge for ln in lines):
                continue
            title = R.clean_title(it.text)
            pool = hand_for(title, hand)
            if not pool:
                continue
            ring = R.number_rings([ln.line for ln in lines])
            segs = R.join_segments([ln.line for ln in lines])
            phone = ' '.join((f'{g} ' if g else '') + t for g, t in segs)
            best = max(pool, key=lambda e: R.similarity(phone, e['text']))
            rows.append(dict(frame=rel, title=title, phone=phone, hand=best['text'], exact=R.norm(phone) == R.norm(best['text']),
                             similarity=round(R.similarity(phone, best['text']), 3)))
    shots = [(R.load(SHOTS / 'relic9/p05.png'), 0), (R.load(SHOTS / 'relic9/p06.png'), 230), (R.load(SHOTS / 'relic9/p08.png'), 282)]
    per = [R.frame_items(eng, fr, k, off) for k, (fr, off) in enumerate(shots)]
    _, top, _ = R.skills_of(R.merge_items(per), [])
    for sk in top:
        e = next(x for x in eye if R.similarity(x['title'], sk['title']) > 0.8)
        rows.append(dict(frame='relic9/p05+p06+p08', title=sk['title'], phone=sk['text_ocr'], hand=e['text'], exact=R.norm(sk['text_ocr']) == R.norm(e['text']),
                         similarity=round(R.similarity(sk['text_ocr'], e['text']), 3)))
    return rows


ACCURACY_FRAMES = ['diva/hl/b08.png', 'diva/hl/b09.png', 'diva/hl/d11535.png', 'diva/hl/d31724.png', 'diva/hl/g3.png', 'diva/hl/k6.png',
                   'diva/si/c4.png', 'diva/si/chk.png', 'diva/si/r10.png', 'diva/si/w2b1.png', 'diva/si/w2b2.png', 'diva/si/w2b3.png', 'diva/si/w2b4.png',
                   'diva/si/w2c0.png', 'diva/si/w2d0.png', 'diva/si/w2e0.png', 'diva/si/w2f0.png', 'diva/si/w2h0.png', 'diva/si/w2i0.png',
                   'diva/si/w6b1.png', 'diva/si/w6b2.png', 'diva/si/w6b3.png', 'diva/si/w6b4.png', 'diva/si/w6d2.png', 'diva/si/w6d3.png', 'diva/si/w6d4.png']


if __name__ == '__main__':
    unittest.main()
