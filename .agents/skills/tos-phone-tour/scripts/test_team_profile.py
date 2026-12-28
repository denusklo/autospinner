"""Work order 87: team profiles (team_profile.py, teams/*.json, --team of turn.py and spin.sh, the pre-entry check). No device.

Replay-proven only: nothing here touched a phone. The recorded frames are read from phone/screenshots of the main folder (read only) and the
tests that need them are skipped when they are not there.
"""
import copy
import io
import json
import os
from contextlib import redirect_stderr
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

import cv2

import defender
import spin_one
import stage_plan
import team_profile as tp
import turn

# work order 106 (issue #74): the folders that this module makes with tempfile.mkdtemp() are removed when it ends
import scratch  # noqa: E402
setUpModule, tearDownModule = scratch.module_fixtures()

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
MAIN = Path(os.environ.get('TOS_SHOTS') or ROOT / 'phone' / 'screenshots')
if not MAIN.is_dir():   # a builder worktree has no local data: the main folder holds it, read only
    MAIN = Path(subprocess.run(['git', '-C', str(ROOT), 'rev-parse', '--path-format=absolute', '--git-common-dir'], capture_output=True, text=True).stdout.strip() or '.').parent / 'phone' / 'screenshots'
EXPECTED = ['1-1', '1-28', '1-29', '1-30', 'preset-holyfruit', 'preset-kurumi', 'preset-newbie', 'preset-tohka']


REAL = HERE.parent / 'teams'


def raw(team_id):
    return json.loads((REAL / f'{team_id}.json').read_text(encoding='utf-8'))


def synthetic(**over):
    """A valid, complete profile (a copy of 1-28 with the fields of a test)."""
    p = raw('1-28')
    p['id'] = p['slot'] = 'test-team'
    p['kind'] = 'preset'
    p['slot'] = None
    p['defaults'] = {'move_time_ms': 4000, 'route_limit': 20, 'combo_policy': 'auto', 'solver': {'first-combos': '5+'}, 'note': 'test'}
    p.update(over)
    return p


class Schema(unittest.TestCase):
    def test_the_schema_file_is_the_schema(self):
        schema = json.loads((tp.SCHEMA_FILE).read_bytes())
        schema.pop('$schema')
        self.assertEqual(schema, tp.SCHEMA)

    def test_every_profile_validates_and_the_set_is_known(self):
        self.assertEqual(tp.ids(), EXPECTED)
        for team_id in EXPECTED:
            with self.subTest(team=team_id):
                p = tp.load(tp.path_of(team_id))
                self.assertEqual(p['id'], team_id)
                for group in ('leader', 'ally', 'team_skill', 'actives'):
                    for e in p['text'][group]:
                        self.assertTrue(e['source'].strip())
                for e in p['ignores']['proven']:
                    self.assertTrue(e['evidence'])
                for name in ('move_time_bonus_s', 'touch_conversion', 'turn_end_conversion', 'badge', 'runes_carry_all_effects'):
                    self.assertTrue(p['board_rules'][name]['source'].strip(), name)

    def test_what_each_profile_says_it_read(self):
        p = {t: tp.load(tp.path_of(t)) for t in EXPECTED}
        self.assertTrue(p['1-28']['read']['text_complete'])
        self.assertFalse(p['preset-holyfruit']['read']['text_complete'])   # the user's example: 聖果使命 is not fully read
        self.assertFalse(p['1-29']['stub'])   # gods/TEAM-1-29.md existed when the profile was written (OCR of the 編輯隊伍 screen)
        self.assertFalse(p['1-29']['read']['text_complete'])
        self.assertEqual((p['1-29']['leader']['card'], p['1-29']['leader']['skill']), (11328, '輕柔化厄'))
        self.assertEqual(p['1-29']['board_rules']['badge']['status'], 'phone-proven')   # played 2026-12-15 (work order 89): the eye badge after 士道
        for t in ('preset-tohka', 'preset-kurumi', 'preset-holyfruit', '1-1', '1-29', '1-30'):
            self.assertTrue(p[t]['read']['gaps'], t)
        self.assertEqual(p['1-28']['leader']['card'], 2962)
        self.assertEqual([m['card'] for m in p['1-28']['members']], [2185, 2860, 2005, 2381])
        # the three ignore lists of 1-28: the five-colour shield is PROVEN NOT, the shape shield proven, the greyed signs are signs only
        ig = p['1-28']['ignores']
        self.assertEqual([e['key'] for e in ig['proven_not']], ['n-colour-shield-5'])
        self.assertIn('shape-shield', [e['key'] for e in ig['proven']])
        self.assertEqual({e['key'] for e in ig['greyed_only']}, {'fixed-combo-shield', 'start-end', 'sticky', 'shatter'})
        self.assertEqual(p['1-28']['board_rules']['badge']['emblem'], 'butterfly')
        self.assertEqual(p['preset-kurumi']['board_rules']['badge']['emblem'], 'eye')
        self.assertEqual(p['preset-tohka']['board_rules']['touch_conversion']['first_touched_to_start_type'], 10)
        self.assertEqual(p['preset-newbie']['board_rules']['turn_end_conversion']['mode'], 'fixed_board')
        # review 87 round 2: the fixed board of 新手適用 was never seen (boards stayed plain): text only; the profile is not complete (5 of 8 actives cut or paraphrased)
        self.assertEqual(p['preset-newbie']['board_rules']['turn_end_conversion']['status'], 'text only')
        self.assertFalse(p['preset-newbie']['read']['text_complete'])
        # 1-29 follows the SECOND read of gods/TEAM-1-29.md: 戰艦火網 (not 艦火網), a fixed board after that active only, two tags, the team skill read to its end
        names = [a['name'] for a in p['1-29']['text']['actives']]
        self.assertTrue(any(n.startswith('戰艦火網') for n in names), names)
        self.assertFalse(any(n.startswith('艦火網') for n in names))
        self.assertEqual(p['1-29']['board_rules']['turn_end_conversion']['mode'], 'fixed_board')
        self.assertIn('ONLY while 琴里 戰艦火網', p['1-29']['board_rules']['turn_end_conversion']['result'])
        self.assertTrue(any('[攻]' in e['title'] for e in p['1-29']['text']['team_skill']))
        self.assertTrue(any('closing line' in e['title'] for e in p['1-29']['text']['team_skill']))
        self.assertEqual(p['1-1']['board_rules']['combo_bonuses'][1]['status'], 'guess')   # the 潘朵拉盒子 bonus is from a web page, not read on the screen
        names28 = [a['name'] for a in p['1-28']['text']['actives']]
        self.assertTrue(any(n.startswith('絕望的詛咒') for n in names28))

    def test_the_profile_of_1_30_holds_what_was_recorded_and_nothing_else(self):
        """Work order 133: the profile was written from recorded frames only (the leader tab of 戰鬥準備, the first boards of the free stage). What no frame shows is `unread`, null or a gap."""
        p = tp.load(tp.path_of('1-30'))
        self.assertEqual((p['stub'], p['read']['text_complete']), (False, False))
        self.assertEqual((p['leader']['skill'], p['leader']['name'], p['leader']['card']), ('蝕時之城', None, None))   # issue #115: no recorded page shows the name or the number of the leader
        self.assertEqual([m['card'] for m in p['members']], [None] * 4)                                          # nor a number of a member: they were named by their portraits
        self.assertEqual((p['text']['ally'], p['text']['team_skill'], p['text']['actives'], p['actives']), ([], [], [], []))   # the two other tabs were never opened
        rules = p['board_rules']
        self.assertEqual({n for n in rules if n != 'combo_bonuses' and rules[n]['status'] != 'unread'}, {'badge'})
        self.assertEqual((rules['badge']['status'], rules['badge']['emblem'], rules['badge']['count']), ('phone-proven', 'eye', 30))
        self.assertEqual((p['defaults']['move_time_ms'], p['defaults']['route_limit'], p['defaults']['solver']), (None, None, {}))
        self.assertEqual(([e['key'] for e in p['ignores']['greyed_only']], p['ignores']['proven']), (['start-end'], []))   # the icon of 起結有序 is greyed with this team: a sign, no proof
        with self.assertRaisesRegex(tp.TeamError, 'incomplete'):   # the tools take it only with the decision of the commander
            tp.for_tools('1-30')
        self.assertEqual(tp.for_tools('1-30', True)['id'], '1-30')
        self.assertIn('turn_end_conversion UNREAD (never read: do not assume none)', tp.team_line(p))

    def test_the_pre_entry_check_of_1_30_reads_what_ocr_reads(self):
        """OCR drops 蝕 on both recorded frames of the slot (`時之城`)."""
        p = tp.load(tp.path_of('1-30'))
        for text in ('時之城', '蝕時之城'):
            self.assertTrue(tp.compare_prep(p, '1-30', [], [text], [], [])['ok'], text)
        for label, text in (('1-29', '時之城'), ('1-30', '輕柔化厄'), (None, '時之城')):
            self.assertFalse(tp.compare_prep(p, label, [], [text], [], [])['ok'], (label, text))

    def test_the_five_column_taps_and_the_leader_swap_are_in_the_profiles(self):
        # moved here from docs/game/preset-teams.md (the page is an index now)
        tohka = raw('preset-tohka')
        sado = next(a for a in tohka['actives'] if a['name'].startswith('聖潔約會'))
        self.assertEqual((sado['needs']['prompt'], sado['needs']['taps']), ('column', 5))
        newbie = raw('preset-newbie')
        watson = next(a for a in newbie['actives'] if a['name'].startswith('靈魂重生'))
        self.assertIn('SWAPS THE LEADER', watson['note'])
        self.assertEqual((watson['needs']['prompt'], watson['needs']['taps']), ('column', 1))
        self.assertTrue(any('Never swap the leader' in n['rule'] for n in newbie['never']))
        self.assertIn('Not tried live', tohka['board_rules']['touch_conversion']['note'])
        self.assertIn('--convert', tohka['board_rules']['touch_conversion']['note'])

    def test_invalid_profiles_are_refused(self):
        base = raw('1-28')
        with tempfile.TemporaryDirectory() as tmp:
            def bad(label, edit, name='1-28'):
                data = copy.deepcopy(base)
                edit(data)
                path = Path(tmp) / f'{name}.json'
                path.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
                with self.subTest(label), self.assertRaises(ValueError):
                    tp.load(path)
            bad('unknown field', lambda d: d.update(extra=1))
            bad('missing field', lambda d: d.pop('never'))
            bad('wrong id', lambda d: d.update(id='1-29'))
            bad('slot team with another slot', lambda d: d.update(slot='1-1'))
            bad('text_complete false without gaps', lambda d: d['read'].update(text_complete=False, gaps=[]))
            bad('stub complete', lambda d: d.update(stub=True))
            bad('bad status', lambda d: d['board_rules']['badge'].update(status='sure'))
            bad('text_complete as a string', lambda d: d['read'].update(text_complete='yes'))
            bad('proven without evidence', lambda d: d['ignores']['proven'][0].update(evidence=[]))
            bad('proven evidence names no battle', lambda d: d['ignores']['proven'][0].update(evidence=['yes it works']))
            bad('a key in two lists', lambda d: d['ignores']['proven_not'].append(copy.deepcopy(d['ignores']['proven'][0])))
            bad('shield-rule is a decision of a wave', lambda d: d['defaults']['solver'].update({'shield-rule': 'clear_all'}))
            bad('max-path pins the search', lambda d: d['defaults']['solver'].update({'max-path': '30'}))
            bad('bad solver value', lambda d: d['defaults']['solver'].update({'first-combos': '0'}))
            bad('route limit too big', lambda d: d['defaults'].update(route_limit=500))
            bad('bad date', lambda d: d['read'].update(date='yesterday'))
            bad('no leader skill for the check', lambda d: d['prep'].update(leader_skill=None))
            bad('no source in a text entry', lambda d: d['text']['leader'][0].update(source=' '))
            bad('complete without team skill', lambda d: d['text'].update(team_skill=[]))
            bad('move time above the tool default 5000 (a longer route needs phone evidence)', lambda d: d['defaults'].update(move_time_ms=5001))
            bad('bool in a number field', lambda d: d['defaults'].update(route_limit=True))


class Loader(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        patcher = patch.object(tp, 'TEAMS', Path(self.tmp.name))
        patcher.start()
        self.addCleanup(patcher.stop)

    def put(self, profile):
        (Path(self.tmp.name) / f'{profile["id"]}.json').write_text(json.dumps(profile, ensure_ascii=False), encoding='utf-8')

    def test_missing_stub_and_incomplete_are_refused(self):
        with self.assertRaises(tp.TeamError) as e:
            tp.resolve('nothing')
        self.assertIn('team_profile.py new', str(e.exception))
        with self.assertRaises(tp.TeamError):
            tp.path_of('../x')
        stub = tp.stub('stubbed', 'slot')
        self.put(stub)
        with self.assertRaises(tp.TeamError) as e:
            tp.for_tools('stubbed', allow_incomplete=True)   # even with the opt-in: a stub is never read
        self.assertIn('stub', str(e.exception))
        incomplete = synthetic(id='half')
        incomplete['read'].update(text_complete=False, gaps=['page 3 not read'])
        self.put(incomplete)
        with self.assertRaises(tp.TeamError) as e:
            tp.for_tools('half')
        self.assertIn('page 3 not read', str(e.exception))
        self.assertEqual(tp.for_tools('half', allow_incomplete=True)['id'], 'half')

    def test_the_team_that_turns_runes_has_its_option(self):
        """Issue #5: P2 turns the first 10 touched runes into the type of the start rune. spin.sh plans that (work order 173); its profile is not read in full, so it still needs the word of the commander."""
        import spin_one
        with patch.object(tp, 'TEAMS', HERE.parent / 'teams'):
            with self.assertRaisesRegex(tp.TeamError, 'incomplete'):
                spin_one.apply_team(['--team=preset-tohka'])
            flags, _, _, line = spin_one.apply_team(['--team=preset-tohka', '--team-incomplete-ok', '--first-wave-no=f'])
            self.assertEqual(flags, ['--first-wave-no=f', '--convert=start:10'])
            self.assertIn(' | flags=--convert=start:10 | ', line)
            self.assertIn('first 10 touched -> start type (text only; spin.sh plans it, turn.py does not)', line)
            self.assertEqual(spin_one.apply_team(['--team=preset-tohka', '--team-incomplete-ok', '--convert=start:5'])[0], ['--convert=start:5'])   # what is typed wins
            self.assertEqual([name for name in tp.ids() if 'convert' in tp.solver_flags(tp.load(tp.path_of(name)))], ['preset-tohka'])
            self.assertEqual(tp.for_tools('1-28')['id'], '1-28')
            with self.assertRaises(tp.TeamError):
                tp.for_tools('preset-holyfruit')
            self.assertEqual(tp.for_tools('preset-holyfruit', allow_incomplete=True)['id'], 'preset-holyfruit')

    def test_the_team_line(self):
        p = synthetic()
        line = tp.team_line(p)
        self.assertEqual(line.count('\n'), 0)
        for part in ('TEAM id=test-team', 'move_time=4000 ms (team default)', 'route_limit=20', 'flags=--first-combos=5+', 'badge board butterfly x30',
                     'proven(the tools relax it with the flag, a lone greyed icon only)=[shape-shield]',
                     'proven(INFORMATION ONLY, never relaxed: play the colours)=[n-colour-shield-4]', 'proven_not=[n-colour-shield-5]', 'relax=OFF (strict demand'):
            self.assertIn(part, line)
        self.assertEqual(tp.proven_split(p), (['shape-shield'], ['n-colour-shield-4']))   # review 87 round 2: the line never shows 四屬盾 as a plain `proven`
        self.assertNotIn('proven=[', line)
        # an unread rule is named in the line (a team with a touch rule that was never read is not a team with none)
        unread = copy.deepcopy(p)
        unread['board_rules']['touch_conversion']['status'] = 'unread'
        self.assertIn('touch_conversion UNREAD', tp.team_line(unread))
        real = tp.team_line(tp.load(REAL / '1-29.json'))
        self.assertIn('badge runes (eye) on some cells (phone-proven)', real)   # work order 89: played, the badge is read
        self.assertIn('INFORMATION ONLY', tp.team_line(tp.load(REAL / '1-28.json')))
        self.assertIn('relax=ON for proven none seen yet', tp.team_line(p, True))
        incomplete = copy.deepcopy(p)
        incomplete['read'].update(text_complete=False, gaps=['page 3 not read'])
        self.assertIn('TEXT INCOMPLETE', tp.team_line(incomplete))


class Tools(unittest.TestCase):
    """turn.options and spin_one.apply_team with a synthetic profile (the real profiles are checked above)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        patcher = patch.object(tp, 'TEAMS', self.dir)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.put(synthetic(id='test-team'))
        self.ref = self.dir / 'ref.png'
        self.ref.write_bytes(b'x')
        self.run_dir = self.dir / 'run'
        self.run_dir.mkdir()

    def put(self, profile):
        (self.dir / f'{profile["id"]}.json').write_text(json.dumps(profile, ensure_ascii=False), encoding='utf-8')

    def opts(self, *args):
        return turn.options([str(self.run_dir), '--wave-ref', str(self.ref), *args])

    def test_turn_takes_move_time_route_limit_and_flags_from_the_profile(self):
        a = self.opts('--team', 'test-team')
        self.assertEqual(a.team['id'], 'test-team')
        self.assertEqual(a.move_time, 4000)
        self.assertEqual(a.team_route_limit, 20)
        self.assertEqual(a.flags, ['--first-combos=5+'])
        self.assertFalse(a.use_team_ignores)
        # typed values win: the profile is the lowest priority
        b = self.opts('--team', 'test-team', '--move-time-ms', '3000', '--first-combos', '6')
        self.assertEqual((b.move_time, b.flags), (3000, ['--first-combos=6']))
        # no --team: nothing changes
        c = self.opts()
        self.assertEqual((c.team, c.team_route_limit, c.flags, c.move_time), (None, None, [], None))
        d = self.opts('--team', 'test-team', '--first-runes', '12')   # a typed target removes the profile's target: never two targets of the first batch
        self.assertEqual(d.flags, ['--first-runes=12'])

    def test_combo_policy_off_is_a_flag(self):
        p = synthetic(id='nopolicy')
        p['defaults'].update(combo_policy='off', solver={})
        self.put(p)
        self.assertEqual(self.opts('--team', 'nopolicy').flags, ['--combo-policy=off'])

    def test_refusals_come_before_any_capture(self):
        self.put(tp.stub('stubbed', 'slot'))
        with self.assertRaises(turn.Stop) as e:
            self.opts('--team', 'stubbed')
        self.assertIn('stub', str(e.exception))
        turning = synthetic(id='turning')
        turning['board_rules']['touch_conversion'].update(first_touched_to_start_type=10)
        self.put(turning)
        with self.assertRaisesRegex(turn.Stop, r'^team_profile:team turning turns the first touched runes into the type of the start rune\. .*: play each move with spin\.sh --team turning$'):   # issue #5: no second look here
            self.opts('--team', 'turning')
        half = synthetic(id='half')
        half['read'].update(text_complete=False, gaps=['x'])
        self.put(half)
        with self.assertRaises(turn.Stop):
            self.opts('--team', 'half')
        self.assertEqual(self.opts('--team', 'half', '--team-incomplete-ok').team['id'], 'half')
        with self.assertRaises(turn.Stop):
            self.opts('--team', 'missing')
        with self.assertRaises(ValueError):
            self.opts('--use-team-ignores')   # needs a profile

    def test_a_plan_names_its_profile_and_the_lowest_priority_is_the_profile(self):
        plan = json.loads((stage_plan.PLANS / 'arena.json').read_text(encoding='utf-8'))
        plan['id'] = 'arena-test'
        plan['team_profile'] = 'test-team'
        plan['defaults'] = {'beam': '800'}
        plan['waves'][0].update(mode='ordinary', solver={'first-combos': '7+'})
        path = self.dir / 'plan.json'
        path.write_text(json.dumps(plan), encoding='utf-8')
        a = turn.options([str(self.run_dir), '--plan', str(path), '--wave', '1'])
        self.assertEqual(a.team['id'], 'test-team')
        flags = dict(f[2:].split('=', 1) for f in a.flags)
        self.assertEqual(flags, {'first-combos': '7+', 'beam': '800'})   # the wave beats the profile's first-combos 5+
        self.assertEqual(a.team_route_limit, 20)
        plan['waves'][0]['solver'] = {'first-runes': '12'}   # the plan names another target: the profile adds no second one
        path.write_text(json.dumps(plan), encoding='utf-8')
        b = turn.options([str(self.run_dir), '--plan', str(path), '--wave', '1'])
        self.assertEqual(dict(f[2:].split('=', 1) for f in b.flags), {'first-runes': '12', 'beam': '800'})
        with self.assertRaises(ValueError):
            turn.options([str(self.run_dir), '--plan', str(path), '--wave', '1', '--team', 'other'])
        plan['use_team_ignores'] = True
        plan['waves'][0]['solver'] = {'first-combos': '7+'}
        path.write_text(json.dumps(plan), encoding='utf-8')
        self.assertTrue(turn.options([str(self.run_dir), '--plan', str(path), '--wave', '1']).use_team_ignores)

    def test_use_team_ignores_needs_an_arena_plan(self):
        with self.assertRaises(ValueError) as e:
            self.opts('--team', 'test-team', '--use-team-ignores')   # a wave-ref run is not an arena plan: no silent no-op
        self.assertIn('ARENA plan', str(e.exception))
        plan = json.loads((stage_plan.PLANS / 'penance.json').read_text(encoding='utf-8'))   # a PvE plan
        plan['team_profile'], plan['use_team_ignores'] = 'test-team', True
        path = self.dir / 'pve.json'
        path.write_text(json.dumps(plan), encoding='utf-8')
        with self.assertRaises(ValueError):
            turn.options([str(self.run_dir), '--plan', str(path)])

    def test_stage_plan_validates_the_profile_name(self):
        plan = json.loads((stage_plan.PLANS / 'arena.json').read_text(encoding='utf-8'))
        path = self.dir / 'p.json'
        def check(**fields):
            path.write_text(json.dumps({**plan, **fields}), encoding='utf-8')
            return stage_plan.load(path)
        self.assertEqual(check(team_profile='test-team')['team_profile'], 'test-team')
        for fields in ({'team_profile': 'no-such-team'}, {'team_profile': 'Bad Id'}, {'use_team_ignores': True},
                       {'team_profile': 'test-team', 'use_team_ignores': 'yes'}):
            with self.subTest(fields), self.assertRaises(ValueError):
                check(**fields)
        self.assertTrue(check(team_profile='test-team', use_team_ignores=True)['use_team_ignores'])

    def test_the_shipped_plans_still_validate_and_the_real_profile_is_named_by_an_arena_plan(self):
        real = json.loads((stage_plan.PLANS / 'arena.json').read_text(encoding='utf-8'))
        with patch.object(tp, 'TEAMS', HERE.parent / 'teams'):
            path = self.dir / 'real.json'
            path.write_text(json.dumps({**real, 'team_profile': '1-28'}), encoding='utf-8')
            self.assertEqual(stage_plan.load(path)['team_profile'], '1-28')
            self.assertEqual(stage_plan.load(stage_plan.PLANS / 'arena.json').get('team_profile'), None)

    def test_spin_one_applies_the_profile_before_device_access(self):
        flags, profile, cap, line = spin_one.apply_team(['--team=test-team', '--first-wave-no=d', '--dry'])
        self.assertEqual(flags, ['--first-wave-no=d', '--dry', '--first-combos=5+', '--move-time-ms=4000'])
        self.assertEqual((profile['id'], cap), ('test-team', 20))
        self.assertTrue(line.startswith('TEAM id=test-team'))
        # typed wins
        flags, *_ = spin_one.apply_team(['--team=test-team', '--first-runes=12', '--first-combos=6', '--move-time-ms=2000'])
        self.assertEqual(sorted(flags), sorted(['--first-runes=12', '--first-combos=6', '--move-time-ms=2000']))
        flags, *_ = spin_one.apply_team(['--team=test-team', '--total-combos=8+'])   # a typed target of any kind removes the profile's target
        self.assertEqual(flags, ['--total-combos=8+', '--move-time-ms=4000'])
        # no team: untouched
        self.assertEqual(spin_one.apply_team(['--dry']), (['--dry'], None, None, None))
        with self.assertRaises(ValueError):
            spin_one.apply_team(['--team-incomplete-ok'])
        with self.assertRaises(ValueError):
            spin_one.apply_team(['--team=test-team', '--team=other'])
        with self.assertRaises(ValueError):   # a stub / unknown profile: a ValueError before any adb call
            spin_one.apply_team(['--team=missing'])

    def test_the_cap_only_makes_the_route_limit_smaller(self):
        class P:   # a drag profile with a known number of cells
            pause_ms, steps, dwell, end_hold, end_rest_ms = 8, 4, 1, 6, 0
        full = spin_one.route_flags(['--move-time-ms=5000'], P)
        room = int(full[-1].split('=')[1])
        self.assertGreater(room, 32)
        self.assertEqual(spin_one.route_flags(['--move-time-ms=5000'], P, cap=32)[-1], '--max-moves=32')
        self.assertEqual(spin_one.route_flags(['--move-time-ms=5000'], P, cap=room + 50)[-1], f'--max-moves={room}')
        self.assertEqual(spin_one.route_flags(['--move-time-ms=1000'], P, cap=32)[-1], spin_one.route_flags(['--move-time-ms=1000'], P)[-1])

    @unittest.skipUnless(shutil.which('bash'), 'no bash')
    def test_spin_sh_checks_the_team_option_before_it_looks_for_a_device(self):
        def run(*args):
            return subprocess.run([shutil.which('bash'), str(HERE / 'spin.sh'), str(self.run_dir), 'team-test', *args, '--dry'], capture_output=True, text=True,
                                  env=dict(os.environ, TOS_SERIAL='none'), timeout=60)
        for bad in ('Bad Id', '1-28;x', '../x', ''):
            r = run('--team', bad)
            self.assertIn('Invalid value for --team', r.stdout + r.stderr, bad)
        r = run('--team=1-28')
        self.assertNotIn('Invalid value for --team', r.stdout + r.stderr)
        self.assertNotIn('Unsupported spin option', r.stdout + r.stderr)
        r = run('--team-incomplete-ok=1')
        self.assertIn('Unsupported spin option', r.stdout + r.stderr)
        r = run('--team=1-28', '--l-groups=1')
        self.assertIn('A mechanic target is solved alone: remove --team', r.stdout + r.stderr)


class Relax(unittest.TestCase):
    """The strict demand is the default; a profile relaxes a defender stop ONLY for a PROVEN ignore, a greyed `proven` icon and the flag."""

    def reading(self, kind='puzzle', ignored=('puzzle:proven',), dots=''):
        return defender.Reading(kind, '', (), 0.95, 0.1, 'tpl', ignored=ignored, dots=dots)

    def test_relax_rules(self):
        p = tp.load(tp.path_of('1-28'))
        self.assertIsNone(tp.relax(p, self.reading(), False))   # the default: strict
        self.assertIsNone(tp.relax(None, self.reading(), True))   # no profile
        r = tp.relax(p, self.reading(), True)
        self.assertEqual((r.key, r.item.split()[0]), ('shape-shield', '指定形狀盾'))
        self.assertIn('TEAM RELAX shape-shield', r.line())
        self.assertIn('night battle 1 wave 1', r.line())
        self.assertIsNone(tp.relax(p, self.reading(ignored=()), True))   # a bright (not greyed) icon: the game does not say the team ignores it
        self.assertIsNone(tp.relax(p, self.reading(ignored=('puzzle:sign',)), True))   # greyed but only a sign in the library
        # proven but not mapped: 四屬盾 is information only; the greyed signs and the proven_not 五屬盾 never relax
        for kind, ignored in (('five_colour', ()), ('combo_exact', ('combo_exact:6:sign',)), ('start_end', ('start_end:sign',)), ('sticky', ('sticky:sign',)), ('shock', ())):
            self.assertIsNone(tp.relax(p, self.reading(kind, ignored, 'w,f,g,l'), True), kind)
        # a profile that does not list the shape shield as proven relaxes nothing
        q = copy.deepcopy(p)
        q['ignores']['greyed_only'].append(q['ignores']['proven'].pop(0))
        self.assertIsNone(tp.relax(q, self.reading(), True))
        # proven_not wins even if someone also lists it as proven (the loader refuses two lists)
        with self.assertRaises(ValueError):
            r2 = copy.deepcopy(p)
            r2['ignores']['proven_not'].append(copy.deepcopy(r2['ignores']['proven'][0]))
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / '1-28.json'
                path.write_text(json.dumps(r2, ensure_ascii=False), encoding='utf-8')
                tp.load(path)

    def test_a_compound_reading_is_never_relaxed(self):
        """Review 87 round 2 (Medium): a greyed plate WITH a mark (hourglass, combo side mark, second icon) or with a second ignored icon keeps the full stop."""
        p = tp.load(tp.path_of('1-28'))
        for label, marks, ignored in (('hourglass side mark', ('time_cut@side',), ('puzzle:proven',)),
                                      ('combo floor side mark', ('combo_floor:6@side',), ('puzzle:proven',)),
                                      ('second icon sticky', ('sticky@slot2',), ('puzzle:proven', 'sticky:sign')),
                                      ('second icon shock', ('shock@slot2',), ('puzzle:proven',)),
                                      ('second icon, a greyed plate too', (), ('puzzle:proven', 'puzzle:proven')),
                                      ('plain second ignored sign', (), ('puzzle:proven', 'combo_exact:6:sign'))):
            with self.subTest(label):
                side = label == 'combo floor side mark'
                r = defender.Reading('puzzle', '', ('--total-combos=6+',) if side else (), 0.95, 0.1, 'tpl', marks=marks, ignored=ignored)
                self.assertIsNone(tp.relax(p, r, True))
                with patch.object(defender, 'read', return_value=r), redirect_stderr(io.StringIO()):
                    if side:
                        # work order 90: the greyed plate WITH a combo side mark is the 洛基 wave of battles 3 and 4 (2026-12-15): the profile's outline_play has the phone evidence
                        # (a plain move with 6 combos, the wave died), so the OUTLINE decision covers exactly this compound; relax() above still refuses it, and without the flag it stops
                        # work order 118 (review 90): the flag of the side mark binds (without it the c1w5 move of 6 combos did nothing under the mark of 7), and no decision is made without the frame
                        frame = cv2.resize(cv2.imread(str(HERE / 'fixtures' / 'wo90' / 'outline' / 'b3w2.png')), (540, 1170), interpolation=cv2.INTER_AREA)
                        self.assertIn('--total-combos=6+', turn.defender_flags(self.args(True), frame, {}, {}))
                        for use, picture in ((False, frame), (True, None)):
                            with self.assertRaises(turn.Stop):
                                turn.defender_flags(self.args(use), picture, {}, {})
                        continue
                    with self.assertRaises(turn.Stop):
                        turn.defender_flags(self.args(True), None, {}, {})
        lone = defender.Reading('puzzle', '', (), 0.95, 0.1, 'tpl', ignored=('puzzle:proven',))
        self.assertIsNotNone(tp.relax(p, lone, True))   # the lone plate still relaxes

    def args(self, use):
        return types.SimpleNamespace(wave=1, move_time=None, time_cut_ms=None, stage={'waves': [{}]}, flags=['--beam=800'],
                                     team=tp.load(tp.path_of('1-28')), use_team_ignores=use)

    def test_turn_defender_flags_strict_by_default_and_relaxed_with_the_flag(self):
        frame = None
        with patch.object(defender, 'read', return_value=self.reading()):
            with redirect_stderr(io.StringIO()):
                with self.assertRaises(turn.Stop) as e:
                    turn.defender_flags(self.args(False), frame, {}, {})
                self.assertIn('plan_handoff:defender_skill:puzzle', str(e.exception))
            buffer, record = io.StringIO(), {}
            with redirect_stderr(buffer):
                flags = turn.defender_flags(self.args(True), frame, record, {})
            self.assertEqual(flags, ['--beam=800'])   # nothing added: a plain move
            self.assertEqual(record['team_relax'], 'shape-shield')
            self.assertIn('TEAM RELAX shape-shield', buffer.getvalue())
        # a not greyed shape plate still stops with the flag on
        with patch.object(defender, 'read', return_value=self.reading(ignored=())):
            with redirect_stderr(io.StringIO()), self.assertRaises(turn.Stop):
                turn.defender_flags(self.args(True), frame, {}, {})
        # other stop kinds still stop with the flag on
        for kind in ('sticky', 'shock', 'unknown', 'time_cut'):
            with patch.object(defender, 'read', return_value=self.reading(kind, ('%s:sign' % kind,))):
                with redirect_stderr(io.StringIO()), self.assertRaises(turn.Stop, msg=kind):
                    turn.defender_flags(self.args(True), frame, {}, {})
        # a colour shield keeps its flags with the flag on (四屬盾 is not relaxed)
        five = defender.Reading('five_colour', '', ['--first-wave-have=w,f,g,l,d'], 0.9, 0.1, 't', dots='f,g,l,w')
        with patch.object(defender, 'read', return_value=five), redirect_stderr(io.StringIO()):
            self.assertIn('--first-wave-have=w,f,g,l,d', turn.defender_flags(self.args(True), frame, {}, {}))

    def test_real_strips_of_the_defender_library(self):
        """The recorded icon strips (arena-1214, fixtures/defender/frames): only the greyed shape plate relaxes; every other icon keeps its demand with the flag on."""
        import cv2
        strip = lambda name: cv2.imread(str(defender.FIXTURES / 'frames' / f'{name}.png'))
        p = tp.load(tp.path_of('1-28'))
        r = defender.read(strip('w86_shape_grey'))
        self.assertEqual((r.kind, r.ignored, r.stop), ('puzzle', ('puzzle:proven',), True))
        self.assertIsNone(tp.relax(p, r, False))
        self.assertEqual(tp.relax(p, r, True).key, 'shape-shield')
        for name in ('w86_ring6_grey', 'w86_whirl_grey', 'w86_splash_grey', 'w86_shield4', 'w86_shield5', 'w86_shock_crest', 'w86_swords_l', 'w86_burst_g'):
            with self.subTest(name):
                self.assertIsNone(tp.relax(p, defender.read(strip(name)), True))
        # the whole decision on a real strip: stop without the flag, a plain move with it
        args = types.SimpleNamespace(wave=1, move_time=None, time_cut_ms=None, stage={'waves': [{}]}, flags=[], team=p, use_team_ignores=False)
        with redirect_stderr(io.StringIO()):
            with self.assertRaises(turn.Stop):
                turn.defender_flags(args, strip('w86_shape_grey'), {}, {})
            args.use_team_ignores = True
            self.assertEqual(turn.defender_flags(args, strip('w86_shape_grey'), {}, {}), [])


class PrepCheck(unittest.TestCase):
    """compare_prep on synthetic readings, then the recorded 戰鬥準備 frames (skipped without the local data)."""

    def p(self, team_id='1-28'):
        return tp.load(tp.path_of(team_id))

    def test_compare_prep_without_ocr(self):
        p = self.p()
        ok = tp.compare_prep(p, '1-28', [], ['倾國媚姿'], [2770], [])
        self.assertTrue(ok['ok'])
        self.assertIn('TEAMCHECK id=1-28 OK', ok['lines'][0])
        bad = {
            'label': tp.compare_prep(p, '1-29', [], ['傾國媚姿'], [2962], []),
            'label unread': tp.compare_prep(p, None, [], ['傾國媚姿'], [2962], []),
            'skill': tp.compare_prep(p, '1-28', [], ['萬惡之源災厄'], [2962], []),
            'skill unread': tp.compare_prep(p, '1-28', [], [], [2962], []),
            'portrait': tp.compare_prep(p, '1-28', [], ['傾國媚姿'], [2860], []),
            'not the screen': tp.compare_prep(p, '1-28', [], ['傾國媚姿'], [2962], [], on_prep_screen=False)}
        for label, r in bad.items():
            with self.subTest(label):
                self.assertFalse(r['ok'])
                self.assertIn('REFUSED', r['lines'][0])
        # the portrait reader gives no candidate: not a refusal (the skill name decides); the helper is information only
        r = tp.compare_prep(p, '1-28', [], ['傾國媚姿'], [], [123])
        self.assertTrue(r['ok'])
        self.assertTrue(any('the helper dialog name decides' in line for line in r['lines']))
        self.assertTrue(any('NOT among the profile helper cards' in line for line in r['lines']))
        self.assertTrue(any('members 2 to 5: not read' in line for line in r['lines']))
        # a preset: the strip band must carry DEFAULT TEAM, the skill name is fuzzy by one character (魔女的詛咒 read as 魔女的咒)
        n = self.p('preset-newbie')
        self.assertTrue(tp.compare_prep(n, None, ['DEFAULTTEAM'], ['魔女的咒'], [], [])['ok'])
        self.assertFalse(tp.compare_prep(n, None, ['隊伍1-28'], ['魔女的咒'], [], [])['ok'])

    def test_label_and_leader_readers(self):
        self.assertEqual(tp.label_of([('隧伍1-28', .9, 185, 407)]), '1-28')
        self.assertEqual(tp.label_of([('隧伍 1 -1', .9, 185, 407)]), '1-1')
        self.assertIsNone(tp.label_of([('DEFAULTTEAM', .9, 180, 440)]))
        self.assertIsNone(tp.label_of([('隧伍1-28', .9, 185, 900)]))   # outside the strip band
        boxes = [('LEADER', 1, 118, 1271), ('魔女的咒', 1, 318, 1272), ('攻撃力', 1, 141, 1124)]
        self.assertEqual(tp.leader_skill_texts(boxes), ['魔女的咒'])
        self.assertEqual(tp.leader_skill_texts([('魔女的咒', 1, 318, 1272)]), [])

    @unittest.skipUnless((MAIN / 'arena-1214' / '18.png').is_file() and (MAIN / 'sat-1212' / '219-after.png').is_file(), 'recorded frames not available')
    def test_recorded_frames_match_and_mismatch(self):
        import helper
        try:
            gallery = helper.Gallery.load()
        except helper.Stop as e:
            self.skipTest(e.message)
        seen = {}
        def check(frame, team):
            if frame not in seen:
                seen[frame] = tp.observe(MAIN / frame, gallery)   # one OCR run per frame
            return tp.check_observed(tp.load(tp.path_of(team)), seen[frame])
        cases = [('arena-1214/18.png', '1-28', True), ('arena-1214/18.png', '1-1', False), ('arena-1214/18.png', 'preset-newbie', False),
                 ('sat-1212/218-after.png', '1-1', True), ('sat-1212/218-after.png', '1-28', False),
                 ('preset-run/13-after.png', 'preset-tohka', True), ('preset-run/13-after.png', 'preset-newbie', False),
                 ('sat-1212/219-after.png', 'preset-newbie', True), ('sat-1212/219-after.png', 'preset-tohka', False),
                 ('relic-list/125-after.png', 'preset-holyfruit', True), ('relic-list/125-after.png', 'preset-kurumi', False)]
        for frame, team, want in cases:
            if not (MAIN / frame).is_file():
                self.fail(f'recorded frame missing: {frame}')   # review 87 round 2: never skip a case silently
            with self.subTest(frame=frame, team=team):
                r = check(frame, team)
                self.assertEqual(r['ok'], want, chr(10).join(r['lines']))
        # the 1-28 frame: label read, skill read, the portrait reader names the other form 2770 (a known near-miss: it is in leader_cards)
        r = check('arena-1214/18.png', '1-28')
        self.assertEqual(r['checks']['label'][0], 'ok')
        self.assertEqual(r['checks']['leader_skill'][0], 'ok')
        self.assertEqual(r['checks']['leader_portrait'][0], 'ok')
        # a frame that is not 戰鬥準備 is refused
        other = MAIN / 'arena-1214' / '01-after.png'
        if other.is_file():
            r = check('arena-1214/01-after.png', '1-28')
            self.assertFalse(r['ok'])
            self.assertEqual(r['checks']['screen'][0], 'MISMATCH')


class Index(unittest.TestCase):
    def test_the_index_of_the_human_page_is_generated_and_current(self):
        doc = ROOT / 'docs' / 'game' / 'preset-teams.md'
        text = doc.read_text(encoding='utf-8')
        block = tp.index_block()
        self.assertIn(block, text.replace('\r\n', '\n'), 'run: team_profile.py index --write docs/game/preset-teams.md')
        for team_id in EXPECTED:
            self.assertIn(f'teams/{team_id}.json', block)
        self.assertIn('TEXT INCOMPLETE', block)
        with tempfile.TemporaryDirectory() as tmp, patch.object(tp, 'TEAMS', Path(tmp)):   # a stub shows in the index
            (Path(tmp) / 'newcomer.json').write_text(json.dumps(tp.stub('newcomer', 'slot'), ensure_ascii=False), encoding='utf-8')
            self.assertIn('STUB: never read', tp.index_block())

    def test_cli_validates_and_writes_a_stub(self):
        out = io.StringIO()
        with patch('sys.stdout', out):
            self.assertEqual(tp.main([]), 0)
        self.assertEqual(out.getvalue().count(': ok'), len(EXPECTED))
        with tempfile.TemporaryDirectory() as tmp, patch.object(tp, 'TEAMS', Path(tmp)):
            with patch('sys.stdout', io.StringIO()):
                tp.main(['new', 'newcomer', '--kind', 'slot'])
                with self.assertRaises(SystemExit):
                    tp.main(['new', 'newcomer', '--kind', 'slot'])   # never overwrites
            made = tp.load(Path(tmp) / 'newcomer.json')
            self.assertTrue(made['stub'])
            with self.assertRaises(tp.TeamError):
                tp.for_tools('newcomer')


class Engine89(unittest.TestCase):
    """Work order 89: the engine block of 1-29 holds the phone facts (replay: the numbers are those of PHONE-HEART-REPORT, GODS-NIGHT-REPORT, DIVA-HELL-REPORT)."""
    def test_engine_of_1_29(self):
        p = tp.load(tp.path_of('1-29'))
        e = p['engine']
        self.assertEqual(e['attackers']['columns'], [0, 1, 5])
        self.assertEqual((e['touch']['gain_per_step'], e['touch']['first_batch_gain'], e['touch']['steps_per_move'], e['touch']['status']), (3, 8, 120, 'phone-proven'))
        self.assertTrue(e['launch']['a_tap_may_miss'] and e['launch']['resets_member'])
        self.assertEqual([a['name'] for a in e['proven_actives']], ['鏖殺公', '冰結傀儡', '聖潔約會', '數據解析', '最後之劍'])   # work order 99: the 5th was added by 8ba35ea (the class had never run: it stood below unittest.main())
        self.assertIn('GO/END marks', e['proven_actives'][0]['does_not_remove'])
        self.assertEqual([m['card'] for m in p['members']], [11328, None, 11323, 11325])   # issue #115: slot 3 has a third 四糸乃 since 2026-12-18 (no page with her number); 琴里 (11329) played the runs
        self.assertIn('third copy', p['members'][1]['name'])
        self.assertEqual(p['helper']['accept'], [11327])
        self.assertEqual([r['outcome'] for r in p['results']], ['cleared', 'cleared', 'cleared'])   # work order 99: a third clear was added later; the class had never run
        self.assertIn(2305170, [h['value'] for h in p['battle_hp']])
        self.assertFalse(any(a['never_cast_live'] for a in p['actives'] if a['member'] != '五河琴里'))

    def test_older_profiles_need_no_engine(self):
        self.assertNotIn('engine', tp.load(tp.path_of('1-28')))

    def test_engine_is_checked(self):
        d = raw('1-29')
        d['engine']['touch']['gain_per_step'] = 0
        path = Path(tempfile.mkdtemp()) / '1-29.json'
        path.write_text(json.dumps(d), encoding='utf-8')
        with self.assertRaises(ValueError):
            tp.load(path)


class Damage113(unittest.TestCase):
    """Work order 113 (issue #53): the measured normal damage of team 1-29 is in the profile (the table of DAMAGE-1-29.md, replay: no new measurement)."""
    def damage(self):
        return tp.load(tp.path_of('1-29'))['engine']['damage']

    def test_the_table_has_the_twelve_measured_moves(self):
        d = self.damage()
        self.assertEqual([m['move'] for m in d['moves']], [f'n{i}' for i in range(2, 14)])
        self.assertEqual([m['skill'] for m in d['moves']], [False] * 6 + [True] * 6)
        self.assertEqual(d['moves'][0]['damage'], 616695299174)
        self.assertEqual(d['moves'][8]['damage'], 13976346149400)   # n10
        self.assertIsNone(d['moves'][11]['damage'])   # n13: covered by a pop-up number, never guessed
        self.assertIn('not counted', d['moves'][11]['note'])
        self.assertIn('uncertain', d['moves'][5]['note'])   # n7

    def test_the_means_agree_with_the_issue_comment(self):
        d = self.damage()
        plain = [m['damage'] for m in d['moves'] if not m['skill']]
        skill = [m['damage'] for m in d['moves'] if m['skill'] and m['damage']]
        self.assertAlmostEqual(sum(plain) / len(plain) / 1e12, 1.42, delta=0.01)    # issue 53: about 1.4 (range 0.24 to 3.1)
        self.assertAlmostEqual(min(plain) / 1e12, 0.24, delta=0.01)
        self.assertAlmostEqual(max(plain) / 1e12, 3.09, delta=0.02)
        self.assertAlmostEqual(sum(skill) / len(skill) / 1e12, 8.59, delta=0.02)    # five readable moves; the comment says about 8.3 with n13 estimated
        self.assertAlmostEqual(min(skill) / 1e12, 2.94, delta=0.01)
        self.assertAlmostEqual(max(skill) / 1e12, 13.98, delta=0.02)
        self.assertGreater(sum(skill) / len(skill), 5 * sum(plain) / len(plain))

    def test_the_block_says_what_it_is_not(self):
        d = self.damage()
        self.assertIn('Normal-attack numbers only', d['reading'])
        self.assertIn('Derived, not measured', d['expected_moves'])
        self.assertIn('no launch', d['setup'])
        self.assertIn('DAMAGE-1-29.md', d['source'])

    def test_a_bad_damage_block_is_refused(self):
        d = raw('1-29')
        d['engine']['damage']['moves'][0]['damage'] = 0
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / '1-29.json'
            path.write_text(json.dumps(d), encoding='utf-8')
            with self.assertRaises(ValueError):
                tp.load(path)

    def test_other_profiles_have_no_damage_block(self):
        self.assertNotIn('damage', tp.load(tp.path_of('1-28')).get('engine', {}))


if __name__ == '__main__':
    unittest.main()
