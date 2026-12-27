"""Work order 94, item 5 (issues #56 and #28): the play sheet is checked before the entry. Offline, no device.

  * the shipped plans: diva-hell (main line 最後之劍) is entry-complete; forged-witch (the W4 method of the user) is REFUSED for its two unknowns that can kill, and passes with the user's words
  * every missing part of a wave is a refusal of `stage_plan.py check --entry`; a sheet that contradicts itself does not load
  * the stop count of a run log (`STOPS n`)
"""
import contextlib
import copy
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

import heart_run
import play_sheet
import stage_plan as sp


def run(argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = sp.sheet_main(argv)
    return code, out.getvalue()


class Plans(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.diva = json.loads((sp.PLANS / 'diva-hell.json').read_text(encoding='utf-8-sig'))
        self.witch = json.loads((sp.PLANS / 'forged-witch.json').read_text(encoding='utf-8-sig'))

    def write(self, plan, name='p.json'):
        path = self.dir / name
        path.write_text(json.dumps(plan, ensure_ascii=False), encoding='utf-8')
        return path

    def problems(self, plan):
        return play_sheet.entry_problems(sp.load(self.write(plan)))

    # ---- the data
    def test_diva_hell_is_entry_complete_with_the_main_line(self):
        plan = sp.load(sp.PLANS / 'diva-hell.json')
        self.assertEqual(play_sheet.entry_problems(plan), [])
        slots = {w['wave']: w['sheet']['kill'].get('launch_slots', []) for w in plan['waves']}
        self.assertEqual({n: 6 in s for n, s in slots.items()}, {1: True, 2: True, 3: True, 4: False, 5: False, 6: False, 7: False})   # 十香 launches on W1 to W3 only
        boss = plan['waves'][6]['sheet']
        self.assertIn('最後之劍', [c['active'] for c in boss['casts']])
        self.assertEqual(boss['kill']['method'], 'skill')
        self.assertIn('BEFORE any move', ' '.join(c['target'] for c in boss['casts']))
        self.assertIn('最後之劍', plan['sheet']['main_line'])
        self.assertIn('--touch-steps 100', ' '.join(boss['tool_notes']['flags']))
        self.assertEqual(len(play_sheet.expected_stops(plan)), 2)

    def test_the_profile_names_the_launch_rule_of_the_main_line(self):
        import team_profile
        engine = team_profile.load(team_profile.path_of('1-29'))['engine']
        self.assertIn('最後之劍', [a['name'] for a in engine['proven_actives']])   # issue 28: the active of the main line is in the profile
        self.assertIn('dialog', engine['ally_charge']['ready_source'])
        self.assertTrue(any(c['seen'] == 'ready' for c in engine['ally_charge']['counts']))

    def test_forged_witch_w4_is_the_method_of_the_user(self):
        plan = sp.load(sp.PLANS / 'forged-witch.json')
        w4 = plan['waves'][3]['sheet']
        self.assertEqual(w4['kill']['method'], 'normal')
        self.assertNotIn('launch_slots', w4['kill'])
        for word in ('全消暗盾', '反首消光符石盾', 'one at a time'):
            self.assertIn(word, plan['sheet']['main_line'] + w4['kill']['reason'] + w4['first_batch'])
        self.assertGreater(w4['kill']['attack_pct'], play_sheet._limit(plan['sheet']))   # both 邦德思基 attack every turn: 18 percent, an EXCEPTION by the order of the user (review 94 M)
        self.assertIn('user, 2026-12-16', w4['kill']['user_method'])
        self.assertIn('AND some Light', w4['first_batch'])   # review 94 M: all Dark AND some Light kills #1 only; no Light is for #2
        self.assertIn('--first-wave-have=d,l', w4['tool_notes']['flags'])
        self.assertTrue(all(w['sheet']['kill']['method'] == 'launch' for w in plan['waves'] if w['wave'] != 4))

    def test_forged_witch_is_refused_for_its_two_unknowns_and_passes_with_the_user_words(self):
        plan = sp.load(sp.PLANS / 'forged-witch.json')
        problems = play_sheet.entry_problems(plan)
        self.assertEqual(len(problems), 3)
        for blocked in ('W2:frozen-counters', 'W4:death-blast-heal', 'W4:all-dark-shield'):
            self.assertTrue(any(blocked in p for p in problems), blocked)
        code, text = run(['check', 'forged-witch', '--entry'])
        self.assertEqual(code, 1)
        self.assertIn('ENTRY REFUSED', text)
        accepted = copy.deepcopy(self.witch)
        accepted['sheet']['acceptances'] = [dict(mechanic='W2:frozen-counters', text='I accept the risk of the counters while frozen', date='2026-12-17'),
                                            dict(mechanic='W4:death-blast-heal', text='I accept: heal to full before the second kill', date='2026-12-17'),
                                            dict(mechanic='W4:all-dark-shield', text='I accept: the opposite shields as I described', date='2026-12-17')]
        self.assertEqual(self.problems(accepted), [])
        code, text = run(['check', str(self.write(accepted)), '--entry'])
        self.assertEqual(code, 0)
        self.assertIn('ENTRY OK', text)
        self.assertIn('ACCEPTED by the user', text)

    # ---- every missing part refuses
    def test_each_missing_part_of_a_wave_is_a_refusal(self):
        for field in ('kill', 'casts', 'first_batch', 'tool_notes', 'decisions', 'mechanics', 'stops'):
            with self.subTest(field=field):
                plan = copy.deepcopy(self.diva)
                del plan['waves'][2]['sheet'][field]
                found = self.problems(plan)
                self.assertTrue(any(p.startswith(f'W3: sheet.{field} is missing') for p in found), found)
        for part in ('overlay', 'marks', 'start', 'flags'):
            plan = copy.deepcopy(self.diva)
            del plan['waves'][0]['sheet']['tool_notes'][part]
            self.assertTrue(any(f'tool_notes.{part} is missing' in p for p in self.problems(plan)))

    def test_a_wave_without_a_sheet_and_a_plan_without_a_sheet(self):
        plan = copy.deepcopy(self.diva)
        del plan['waves'][4]['sheet']
        self.assertIn('W5: no sheet', self.problems(plan))
        plan = json.loads((sp.PLANS / 'momoyama.json').read_text(encoding='utf-8-sig'))
        found = self.problems(plan)
        self.assertEqual(len(found), 1)
        self.assertIn('no sheet', found[0])
        self.assertEqual(run(['check', 'momoyama', '--entry'])[0], 1)
        self.assertEqual(run(['check', 'momoyama'])[0], 0)   # without --entry the old plan is valid

    def test_the_decisions_hp_limit_and_missed_launch(self):
        plan = copy.deepcopy(self.diva)
        plan['waves'][0]['sheet']['decisions'] = [d for d in plan['waves'][0]['sheet']['decisions'] if d['case'] != 'hp_limit']
        self.assertTrue(any('no hp_limit' in p for p in self.problems(plan)))
        plan = copy.deepcopy(self.diva)
        plan['waves'][2]['sheet']['decisions'] = [d for d in plan['waves'][2]['sheet']['decisions'] if d['case'] != 'missed_launch']
        self.assertTrue(any('W3' in p and 'no missed_launch' in p for p in self.problems(plan)))
        plan = copy.deepcopy(self.witch)   # W4 is a normal kill: no missed_launch needed
        self.assertFalse(any('W4' in p and 'missed_launch' in p for p in self.problems(plan)))

    def test_an_unknown_that_can_kill_blocks_unless_the_user_accepted(self):
        plan = copy.deepcopy(self.diva)
        plan['waves'][2]['sheet']['mechanics'][0] = dict(id='count-shield-23', text='首消 23 粒數盾 - 反擊 (unproven in this plan)', status='unknown', can_kill=True, covers=['首消 23 粒數盾 - 反擊'])
        found = self.problems(plan)
        self.assertEqual(len([p for p in found if 'UNKNOWN and can kill' in p]), 1)
        plan['sheet']['acceptances'] = [dict(mechanic='W3:count-shield-23', text='go ahead, accepted', date='2026-12-17')]
        self.assertEqual(self.problems(plan), [])

    def test_an_unknown_that_cannot_kill_does_not_block(self):
        self.assertTrue(any(m['status'] == 'unknown' and not m['can_kill'] for w in self.diva['waves'] for m in w['sheet']['mechanics']))   # W6 嗜血屠刀 grace: unknown
        self.assertEqual(self.problems(self.diva), [])

    def test_a_bar_skill_that_no_mechanic_covers_is_a_refusal(self):
        plan = copy.deepcopy(self.diva)
        plan['waves'][5]['sheet']['mechanics'] = [m for m in plan['waves'][5]['sheet']['mechanics'] if m['id'] != 'abyss-gauge']
        found = self.problems(plan)
        self.assertTrue(any('深淵滅 300%' in p and 'no mechanic' in p for p in found), found)

    # ---- the sheet that contradicts itself does not load
    def invalid(self, plan, pattern):
        path = self.write(plan)
        with self.assertRaisesRegex(ValueError, pattern):
            sp.load(path)

    def test_normal_needs_the_stated_small_attack(self):
        plan = copy.deepcopy(self.witch)
        del plan['waves'][3]['sheet']['kill']['user_method']
        self.invalid(plan, 'rule allows 10%')   # 18 percent without the order of the user
        plan = copy.deepcopy(self.diva)
        plan['waves'][0]['sheet']['kill'] = dict(method='normal', reason='x', attack_pct=29)
        self.invalid(plan, 'rule allows 10%')
        plan = copy.deepcopy(self.witch)
        del plan['waves'][3]['sheet']['kill']['attack_pct']
        self.invalid(plan, 'states attack_pct')
        plan = copy.deepcopy(self.witch)
        plan['sheet']['normal_rule']['max_attack_pct'] = 30   # a looser rule is the sheet's own word, stated
        plan['waves'][3]['sheet']['kill']['attack_pct'] = 25
        del plan['waves'][3]['sheet']['kill']['user_method']
        sp.load(self.write(plan))
        plan = copy.deepcopy(self.witch)
        del plan['sheet']['normal_rule']
        self.assertTrue(any('normal_rule is missing' in p for p in self.problems(plan)))   # entry: the rule must be stated (the default limit applies to the check)

    def test_the_methods_and_their_fields(self):
        plan = copy.deepcopy(self.diva)
        del plan['waves'][0]['sheet']['kill']['launch_slots']
        self.invalid(plan, 'names launch_slots')
        plan = copy.deepcopy(self.witch)
        plan['waves'][3]['sheet']['kill']['launch_slots'] = [1]
        self.invalid(plan, 'not to a normal kill')
        plan = copy.deepcopy(self.diva)
        plan['waves'][6]['sheet']['casts'] = []
        self.invalid(plan, 'names the casts that kill')
        plan = copy.deepcopy(self.diva)
        plan['waves'][0]['sheet']['kill']['method'] = 'magic'
        self.invalid(plan, 'invalid type or value')

    def test_proven_needs_its_evidence_and_ids_are_unique(self):
        plan = copy.deepcopy(self.diva)
        del plan['waves'][0]['sheet']['mechanics'][0]['evidence']
        self.invalid(plan, 'without evidence')
        plan = copy.deepcopy(self.diva)
        plan['waves'][0]['sheet']['mechanics'].append(copy.deepcopy(plan['waves'][0]['sheet']['mechanics'][0]))
        self.invalid(plan, 'twice')
        plan = copy.deepcopy(self.diva)
        plan['waves'][0]['sheet']['mechanics'][0]['evidence']['kind'] = 'wiki'
        self.invalid(plan, 'invalid type or value')   # the evidence is a stage or a free-stage test, never a wiki text

    def test_acceptances_name_a_mechanic_and_carry_words(self):
        plan = copy.deepcopy(self.witch)
        plan['sheet']['acceptances'] = [dict(mechanic='W9:none', text='this mechanic does not exist', date='2026-12-17')]
        self.invalid(plan, 'is not a mechanic')
        plan['sheet']['acceptances'] = [dict(mechanic='W2:frozen-counters', text='ok', date='2026-12-17')]
        self.invalid(plan, "user's words")

    def test_a_wave_sheet_needs_the_plan_sheet(self):
        plan = copy.deepcopy(self.diva)
        del plan['sheet']
        self.invalid(plan, 'plan has no sheet field')

    def test_the_other_shipped_plans_still_load(self):
        for path in sorted(sp.PLANS.glob('*.json')):
            with self.subTest(plan=path.name):
                sp.load(path)

    # ---- heart_run --show
    def test_heart_run_show_prints_the_sheet(self):
        shown = {}
        for ref in ('diva-hell', 'forged-witch'):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(heart_run.main([ref, '--show']), 0)
            text = shown[ref] = out.getvalue()
            self.assertIn(f'PLAY SHEET of {ref}', text)
            self.assertIn('EXPECTED STOPS', text)
            self.assertIn('ENTRY CHECK', text)
        self.assertIn('CAST 最後之劍', shown['diva-hell'])
        self.assertIn('ENTRY CHECK: complete', shown['diva-hell'])
        self.assertIn('3 problem(s), entry refused', shown['forged-witch'])


class Stops(unittest.TestCase):
    LOG = [
        '15:37:26 m90 (W1 move) refused before touch: GuardRefusal 5,4:Dark+ (position mark). HAND line to Commander.',
        '16:02:09 m98 W6: not dead, gauge 0%. STOP: report.',
        '16:04:34 m98 video g133: the banner shows 2 hits. STOP, report',
        '16:20:00 a line without a stop word, stop is lower case',
        '01:12:34 city: recorder STOP',
        '20:21:17 recorder STOP + pkill (storage full dialog)',
        '19:28:27 G8 W6 text read; WAIT: 2-hit kill on a one-colour board = tell commander first',
        '22:54:19 G5 W5 m399 GuardRefusal. HAND; HP full and then STOP too',
        '22:45:32 G5 m398 W4 died. Revive dialog. NO TAP: ask commander',
        '20:18:58 G5 W2 freeze 2; no drag, wait for commander',
    ]
    CLOSED = LOG + ['23:30:00 STOPS 7 (HAND 2, STOP 3, WAIT 2) expected 3']

    def test_the_count(self):
        n, kinds = play_sheet.count_stops(self.LOG)
        self.assertEqual((n, kinds), (7, {'HAND': 2, 'STOP': 3, 'WAIT': 2}))   # one line is one stop; plain words count (review 94 M); a recorder STOP and a STOPS line are not stops

    def test_the_default_scope_is_the_run_since_the_last_stops_line(self):
        """Review 94 M: the documented command has no --after; the log holds many runs. A closed run is not counted again."""
        self.assertEqual(play_sheet.count_stops(self.CLOSED)[0], 0)
        later = self.CLOSED + ['23:40:00 next run: m1 refused. HAND', '23:50:00 W2 STOP: ask']
        self.assertEqual(play_sheet.count_stops(later), (2, {'HAND': 1, 'STOP': 1}))
        self.assertEqual(play_sheet.count_stops(later, whole=True)[0], 7 + 2)

    def test_after_the_start_of_the_run(self):
        n, kinds = play_sheet.count_stops(self.LOG, after='W6 text read')
        self.assertEqual(n, 3)
        with self.assertRaises(ValueError):
            play_sheet.count_stops(self.LOG, after='no such line')

    def test_the_stops_line(self):
        self.assertEqual(play_sheet.stops_line(5, {'HAND': 2, 'STOP': 2, 'WAIT': 1}, 3), 'STOPS 5 (HAND 2, STOP 2, WAIT 1) expected 3')
        self.assertEqual(play_sheet.stops_line(0, {}), 'STOPS 0')

    def test_the_command_appends_the_line_and_does_not_count_it_again(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / 'actions.log'
            log.write_text('\n'.join(self.LOG[:3]), encoding='utf-8')   # no final newline: the line must not be glued to the last one
            code, text = run(['stops', str(log), '--plan', 'diva-hell', '--append'])
            self.assertEqual(code, 0)
            self.assertIn('STOPS 3 (HAND 1, STOP 2) expected 2', text)
            lines = log.read_text(encoding='utf-8').splitlines()
            self.assertEqual(len(lines), 4)
            self.assertTrue(lines[-1].endswith('STOPS 3 (HAND 1, STOP 2) expected 2'))
            code, text = run(['stops', str(log)])
            self.assertEqual(text.strip(), 'STOPS 0')   # the run is closed by the appended line (the default scope)
            self.assertEqual(run(['stops', str(log), '--whole'])[1].strip(), 'STOPS 3 (HAND 1, STOP 2)')
            self.assertEqual(run(['stops', str(log), '--after', 'missing text'])[0], 1)
            self.assertEqual(run(['stops', str(Path(tmp) / 'nothing.log')])[0], 1)


class Round2(Plans):
    """Review 94 round 1: the High and Medium findings as regression tests."""

    def test_h1_the_sheet_and_the_heart_moves_of_diva_hell_say_the_same(self):
        plan = sp.load(sp.PLANS / 'diva-hell.json')
        launches = {w['wave']: sorted({s for m in w['heart']['moves'] for s in m['launch']}) for w in plan['waves']}
        self.assertEqual(launches, {1: [1, 2, 6], 2: [1, 2, 6], 3: [1, 2, 6], 4: [1, 2], 5: [1, 2], 6: [1, 2], 7: [1, 2]})   # 十香 launches on W1 to W3 only (W7 bar 2 is the cast)
        last = plan['waves'][6]['heart']['moves'][-1]
        self.assertEqual((last['casts'][0]['active'], last['no_drag'], last['launch'], last['kills']), ('最後之劍', True, [], True))
        self.assertEqual(plan['engine']['base_flags'][-1], '--touch-steps 100')
        for n in (4, 5, 6, 7):
            self.assertIn('--touch-route', plan['waves'][n - 1]['sheet']['tool_notes']['flags'])
            self.assertTrue(all(m['route'] in ('touch-route', 'hand') for m in plan['waves'][n - 1]['heart']['moves']))
        self.assertEqual(plan['waves'][4]['heart']['moves'][0]['casts'][0]['active'], '冰結傀儡')   # BEFORE the first move of W5 in 4 of 4 runs
        self.assertEqual(plan['waves'][4]['sheet']['casts'][0]['active'], '冰結傀儡')

    def test_h1_a_contradiction_between_the_sheet_and_the_heart_moves_is_refused(self):
        plan = copy.deepcopy(self.diva)
        plan['waves'][4]['heart']['moves'][0]['launch'] = [1, 2, 6]    # the line of runs 1 to 3: 十香 launches on W5
        plan['waves'][4]['heart']['moves'][0]['hearts'] = '0/0/100'; plan['waves'][4]['heart']['moves'][0]['touch_cols'] = ['0:34,1:34,5:6']   # (slot 6 needs its 100 from the bank: the load rule of round 4)
        found = self.problems(plan)
        self.assertTrue(any(p.startswith('W5: the sheet launches slots [1, 2] but the heart moves launch [1, 2, 6]') for p in found), found)
        plan = copy.deepcopy(self.diva)
        plan['waves'][4]['sheet']['tool_notes']['flags'] = ['--touch-route', '--touch-steps 120']
        self.assertTrue(any('--touch-steps [120] but the plan engine says [100]' in p for p in self.problems(plan)))
        plan = copy.deepcopy(self.diva)
        plan['waves'][6]['sheet']['casts'] = [c for c in plan['waves'][6]['sheet']['casts'] if c['active'] != '最後之劍']
        self.assertTrue(any('casts 最後之劍 without a drag but the sheet has no' in p for p in self.problems(plan)))

    def test_h1_a_no_drag_move_is_strict(self):
        plan = copy.deepcopy(self.diva)
        plan['waves'][6]['heart']['moves'][-1]['launch'] = [1]
        self.invalid(plan, 'a no_drag move casts 最後之劍')
        plan = copy.deepcopy(self.diva)
        plan['waves'][6]['heart']['moves'][-1]['casts'] = [dict(active='鏖殺公', target='x')]
        self.invalid(plan, 'a no_drag move casts 最後之劍')

    def test_h2_a_skill_of_the_stage_reading_that_no_mechanic_covers_blocks_a_plan_without_a_heart_block(self):
        plan = copy.deepcopy(self.witch)
        w4 = plan['waves'][3]['sheet']
        w4['mechanics'] = [m for m in w4['mechanics'] if m['id'] != 'attack-first-shield']
        found = self.problems(plan)
        self.assertTrue(any('`攻前盾` (skills_read) is in no mechanic' in p for p in found), found)
        plan = copy.deepcopy(self.witch)
        del plan['waves'][3]['sheet']['skills_read']
        self.assertTrue(any('W4: sheet.skills_read is missing' in p for p in self.problems(plan)))
        plan['waves'][3]['sheet']['skills_read'] = []
        self.assertTrue(any('skills_read is empty' in p for p in self.problems(plan)))

    def test_h2_every_wave_of_forged_witch_lists_what_the_stage_reading_shows(self):
        plan = sp.load(sp.PLANS / 'forged-witch.json')
        self.assertTrue(all(w['sheet']['skills_read'] for w in plan['waves']))
        self.assertIn('攻前盾', plan['waves'][3]['sheet']['skills_read'])
        self.assertIn('終結倒數', plan['waves'][5]['sheet']['skills_read'])

    def test_m1_an_unknown_that_names_a_lethal_line_cannot_say_can_kill_false_without_a_reason(self):
        plan = copy.deepcopy(self.witch)
        for m in plan['waves'][3]['sheet']['mechanics']:
            if m['id'] in ('death-blast-heal', 'all-dark-shield'):
                m['can_kill'] = False
        found = self.problems(plan)
        self.assertEqual(len([p for p in found if 'says can_kill false without not_lethal_because' in p]), 2, found)
        self.assertFalse([p for p in found if 'UNKNOWN and can kill' in p and 'W4' in p])
        for m in plan['waves'][3]['sheet']['mechanics']:
            if m['id'] in ('death-blast-heal', 'all-dark-shield'):
                m['not_lethal_because'] = 'a stated reason'
        self.assertFalse([p for p in self.problems(plan) if 'W4' in p])   # the reason is the writer's word, and it is printed

    def test_m1_the_shipped_unknown_bloodthirst_gives_its_reason_and_the_plan_moves_at_full_hp(self):
        plan = sp.load(sp.PLANS / 'diva-hell.json')
        m = next(m for m in plan['waves'][5]['sheet']['mechanics'] if m['id'] == 'bloodthirst')
        self.assertEqual((m['status'], m['can_kill']), ('unknown', False))
        self.assertIn('full HP', m['not_lethal_because'])
        hp = next(d for d in plan['waves'][5]['sheet']['decisions'] if d['case'] == 'hp_limit')
        self.assertIn('FULL HP', hp['rule'])
        del m['not_lethal_because']
        self.assertTrue(any('bloodthirst is UNKNOWN' in p for p in play_sheet.entry_problems(plan)))

    def test_m2_the_normal_exception_of_the_user_is_printed(self):
        text = play_sheet.render(sp.load(sp.PLANS / 'forged-witch.json'))
        self.assertIn('EXCEPTION to the normal-kill limit: the order of the user', text)
        self.assertIn('skills read: 攻前盾', text)


class Round3(Plans):
    """Review 94 round 2: the farm columns, the stage reading, the facts of W6 (regression tests)."""

    def test_h_every_touch_route_move_of_a_sheet_plan_names_the_farm_columns(self):
        plan = sp.load(sp.PLANS / 'diva-hell.json')
        for n in (4, 5, 6, 7):
            for m in plan['waves'][n - 1]['heart']['moves']:
                if m['route'] == 'touch-route':
                    self.assertTrue(m['touch_cols'], (n, m['expect']))
                    for cand in m['touch_cols']:
                        cols = {int(x.split(':')[0]) for x in cand.split(',')}
                        self.assertIn(5, cols)                                  # the farm of 十香
                        self.assertLessEqual(cols, {s - 1 for s in m['launch']} | {5})   # only the launch slots and column 5
        first = {n: plan['waves'][n - 1]['heart']['moves'][0]['touch_cols'][0] for n in (4, 5, 6, 7)}
        self.assertEqual(first, {4: '0:34,1:34,5:22', 5: '0:34,1:34,5:12', 6: '0:34,1:34,5:18', 7: '5:90'})   # runs 5 to 7 (m176, m158, m160, m180): the fresh start of W4 charges slots 1 and 2
        for n in (4, 5, 6, 7):   # round 4: the columns are per move; the sheet flags carry none (one flag cannot serve two moves with different banks)
            self.assertIn('--touch-route', plan['waves'][n - 1]['sheet']['tool_notes']['flags'])
            self.assertFalse(any(f.startswith('--touch-cols') for f in plan['waves'][n - 1]['sheet']['tool_notes']['flags']))

    def test_h_the_derived_flags_carry_the_columns(self):
        import heart_run
        plan = heart_run.load_plan('diva-hell')
        wave = plan['waves'][5]
        self.assertIn('--touch-cols=0:34,1:34,5:18', heart_run.planner_flags(plan, wave, wave['heart']['moves'][0]))
        wave = plan['waves'][0]   # a two-phase move has none
        self.assertFalse([f for f in heart_run.planner_flags(plan, wave, wave['heart']['moves'][0]) if f.startswith('--touch-cols')])

    def test_h_a_touch_route_move_of_a_sheet_plan_without_columns_does_not_load(self):
        plan = copy.deepcopy(self.diva)
        del plan['waves'][5]['heart']['moves'][0]['touch_cols']
        self.invalid(plan, 'names touch_cols')

    def test_h_the_columns_are_strict(self):
        for bad in ('0:34,1:34', '2:10,5:10', '0:60,1:60,5:10', '0:34,0:34,5:10', '5:101'):
            plan = copy.deepcopy(self.diva)
            plan['waves'][5]['heart']['moves'][0]['touch_cols'] = [bad]
            with self.subTest(bad=bad):
                self.invalid(plan, 'touch_cols|invalid text')
        plan = copy.deepcopy(self.diva)
        plan['waves'][5]['heart']['moves'][0]['touch_cols'] = ['0:34,1:34,5:18', '5:ab']
        self.invalid(plan, 'invalid text')

    def test_a_column_can_charge_a_slot_for_a_later_move_only(self):
        """Issue #163: W2 move 2 launches slot 1 and charges slot 2 for move 3 (runs 5 to 7). The last move that launches has nobody to charge for."""
        self.assertEqual([(m['launch'], m['touch_cols'][0]) for m in sp.load(sp.PLANS / 'diva-hell.json')['waves'][1]['heart']['moves'][1:3]], [([1], '0:34,1:34,5:15'), ([2, 1, 6], '0:34,5:22')])
        plan = copy.deepcopy(self.diva)
        plan['waves'][6]['heart']['moves'][1].update(launch=[1], touch_cols=['0:34,1:34,5:18'])
        self.invalid(plan, 'Wave 7 move 2: touch_cols .* that this move or a later one launches')

    def test_a_wave_with_moves_of_both_kinds_names_both_flags(self):
        for lost, words in (('--touch-route', 'W2: the heart moves are touch-route but the sheet flags are not'), ('--touch-two-phase', 'W2: the heart moves are two-phase but the sheet flags lack')):
            plan = copy.deepcopy(self.diva)
            self.assertEqual({m['route'] for m in plan['waves'][1]['heart']['moves']}, {'two-phase', 'touch-route'})
            plan['waves'][1]['sheet']['tool_notes']['flags'].remove(lost)
            self.assertTrue(any(words in p for p in self.problems(plan)), lost)
        plan = copy.deepcopy(self.diva)
        plan['waves'][3]['sheet']['tool_notes']['flags'].append('--touch-two-phase')   # W4 has touch-route moves only
        self.assertTrue(any('W4: the heart moves are touch-route but the sheet flags are not' in p for p in self.problems(plan)))

    def test_h_the_sheet_flags_must_be_the_flags_of_the_moves(self):
        plan = copy.deepcopy(self.diva)
        plan['waves'][3]['sheet']['tool_notes']['flags'] = ['--touch-route', '--touch-cols=5:N', '--touch-steps 100']       # the placeholder of round 2
        self.assertTrue(any('W4: the sheet flags carry --touch-cols: the columns are per move' in p for p in self.problems(plan)))
        plan = copy.deepcopy(self.diva)
        plan['waves'][3]['sheet']['tool_notes']['flags'] = ['--touch-two-phase', '--touch-cols=5:70', '--touch-steps 100']
        self.assertTrue(any('W4: the heart moves are touch-route but the sheet flags are not' in p for p in self.problems(plan)))
        plan = copy.deepcopy(self.diva)
        plan['waves'][0]['sheet']['tool_notes']['flags'] = ['--touch-steps 100']
        self.assertTrue(any('W1: the heart moves are two-phase but the sheet flags lack' in p for p in self.problems(plan)))
        plan = copy.deepcopy(self.diva)
        plan['waves'][4]['sheet']['tool_notes']['flags'].append('--touch-cols=0:34,5:40')                                 # any --touch-cols in the sheet
        self.assertTrue(any('W5: the sheet flags carry --touch-cols' in p for p in self.problems(plan)))

    def test_h_a_heart_cast_that_the_sheet_does_not_have_is_refused(self):
        plan = copy.deepcopy(self.diva)
        plan['waves'][4]['sheet']['casts'] = []
        self.assertTrue(any('W5: the heart moves cast 冰結傀儡 but the sheet has no such cast' in p for p in self.problems(plan)))

    def test_h_a_skill_wave_states_and_keeps_its_launch_slots(self):
        plan = copy.deepcopy(self.diva)
        plan['waves'][6]['heart']['moves'][0]['launch'] = [1, 2, 6]
        self.assertTrue(any(p.startswith('W7: the sheet launches slots [1, 2] but the heart moves launch [1, 2, 6]') for p in self.problems(plan)))
        plan = copy.deepcopy(self.witch)
        plan['waves'][3]['heart'] = dict(bars=[], moves=[])
        # a normal kill with launches in the heart block (the schema of a heart block is not met by this stub: the refusal is the load)
        with self.assertRaises(ValueError):
            sp.load(self.write(plan))

    def test_m_the_sheet_is_compared_with_the_stage_reading(self):
        """Review 94 round 2 M: delete the mechanic AND its title in skills_read: ENTRY OK. With the stage reading the title is still in the reading."""
        plan = copy.deepcopy(self.witch)
        w4 = plan['waves'][3]['sheet']
        w4['mechanics'] = [m for m in w4['mechanics'] if m['id'] != 'attack-first-shield']
        w4['skills_read'] = [t for t in w4['skills_read'] if t != '攻前盾']
        plan['sheet']['acceptances'] = [dict(mechanic=m, text='accepted for this test', date='2026-12-17') for m in ('W2:frozen-counters', 'W4:death-blast-heal', 'W4:all-dark-shield')]
        self.assertEqual(self.problems(plan), [])                             # the writer's own list: nothing to compare with
        reading = self.reading(plan, {4: ['攻前盾', '全消暗盾']})
        loaded = sp.load(self.write(plan))
        found = play_sheet.entry_problems(loaded, reading)
        self.assertEqual(len(found), 1)
        self.assertTrue(found[0].startswith('W4: the stage reading shows the skill `攻前盾` and no mechanic of the sheet covers it'), found)

    @staticmethod
    def reading(plan, titles, drop=(), extra=()):
        """A STAGE-INFO.json stand-in: a row for every wave of the plan (RANDOM, WAVE 2.., BOSS) with the given titles per plan wave."""
        last = len(plan['waves'])
        rows = []
        for n in range(1, last + 1):
            label = 'RANDOM' if n == 1 else 'BOSS' if n == last else f'WAVE {n}'
            if n in drop:
                continue
            rows.append(dict(label=label, enemies=[dict(bars=[dict(skills=[dict(title=f'【{t}】') for t in titles.get(n, [])])])]))
        return dict(waves=rows + [dict(label=l, enemies=[]) for l in extra])

    def test_m_the_wave_rows_of_the_phone_map_to_the_plan(self):
        plan = sp.load(sp.PLANS / 'forged-witch.json')
        reading = dict(waves=[dict(label=lab, enemies=[dict(bars=[dict(skills=[dict(title=f'【{lab} t】')])])]) for lab in ('WAVE 2', 'WAVE 3', 'BOSS', 'RANDOM')])
        got = play_sheet.skill_titles(reading, plan)
        self.assertEqual(got, {2: {'WAVE2t'}, 3: {'WAVE3t'}, 6: {'BOSSt'}, 1: {'RANDOMt'}})

    def test_m_the_command_takes_a_stage_reading_and_says_when_it_did_not(self):
        code, text = run(['check', 'diva-hell', '--entry'])
        self.assertEqual(code, 0)
        self.assertIn('NOT compared with a stage reading', text)
        reading = self.dir / 'STAGE-INFO.json'
        reading.write_text(json.dumps(dict(waves=[dict(label='WAVE 3', enemies=[dict(bars=[dict(skills=[dict(title='【一個新技能】')])])])])), encoding='utf-8')
        code, text = run(['check', 'diva-hell', '--entry', '--stage-info', str(reading)])
        self.assertEqual(code, 1)
        self.assertIn('W3: the stage reading shows the skill `一個新技能`', text)
        self.assertEqual(run(['check', 'diva-hell', '--entry', '--stage-info', str(self.dir / 'none.json')])[0], 1)

    def test_m_the_lines_of_the_diva_waves_are_all_carried(self):
        plan = sp.load(sp.PLANS / 'diva-hell.json')
        for n, titles in {2: ['20 次受擊護盾 - 暗', '減傷抗性', '符石轉換'], 3: ['魂暈', '隱身'], 4: ['全消暗盾', '反首消光符石盾'], 5: ['首消不同種類盾 - 5 組'], 6: ['無法控制'],
                          7: ['無法控制', '首消相同種類盾 - 5 組', '消光禁咒']}.items():
            ws = plan['waves'][n - 1]['sheet']
            covered = ' '.join(m['text'] + ' ' + ' '.join(m.get('covers', [])) for m in ws['mechanics'])
            for t in titles:
                self.assertIn(t, ws['skills_read'])
                self.assertIn(t, covered)

    def test_m_the_facts_of_w6_are_not_written_as_four_of_four(self):
        plan = sp.load(sp.PLANS / 'diva-hell.json')
        w6 = plan['waves'][5]['sheet']
        self.assertIn('in runs 5 and 6 it died in ONE move', w6['kill']['reason'])
        self.assertIn('30% and 40%', w6['kill']['reason'])
        self.assertNotIn('the kill is free;', w6['first_batch'])
        self.assertTrue(any(d['case'] == 'other' and 'FIRST move' in d['rule'] and '60%' in d['rule'] for d in w6['decisions']))
        self.assertIn('RUN 4', plan['sheet']['main_line'])
        self.assertEqual(plan['waves'][5]['min_hp_percent'], 100)   # the heart block says the same as the sheet (full HP)
        self.assertIn('FULL HP', ' '.join(plan['waves'][5]['heart']['stop']).upper().replace('FULL', 'FULL'))

    def test_low_the_old_line_text_of_w7_is_gone(self):
        plan = sp.load(sp.PLANS / 'diva-hell.json')
        w7 = plan['waves'][6]
        self.assertNotIn('hearts of the team', json.dumps(w7['sheet']))
        self.assertNotIn('freeze it before the first move', w7['heart']['bars'][1]['danger'][0].replace('without it freeze it before the first move (fallback)', ''))
        self.assertIn('最後之劍', w7['heart']['bars'][1]['danger'][0])

    def test_low_the_w4_hp_rule_of_forged_witch_is_before_each_kill(self):
        plan = sp.load(sp.PLANS / 'forged-witch.json')
        rule = next(d for d in plan['waves'][3]['sheet']['decisions'] if d['case'] == 'hp_limit')['rule']
        self.assertTrue(rule.startswith('Before each KILL move'))

class Round4(Plans):
    """Review 94 round 3: W4 charges the launch slots, the stage reading is strict, the HP rules of W6 and W7, the recorder drains first."""
    reading = staticmethod(Round3.reading)

    def test_h_a_candidate_that_cannot_charge_a_launch_slot_does_not_load(self):
        """The planner says ok for `5:70` on W4 and slots 1 and 2 stay at 0 to 24 hearts: the load refuses it (start value plus 3 per step under the target)."""
        plan = copy.deepcopy(self.diva)
        plan['waves'][3]['heart']['moves'][0]['touch_cols'] = ['5:70']
        self.invalid(plan, 'slot 1 starts from 0/0/0 and cannot reach 100')
        plan = copy.deepcopy(self.diva)
        plan['waves'][5]['heart']['moves'][0]['touch_cols'] = ['5:100']
        self.invalid(plan, 'slot 1 starts from')
        plan = copy.deepcopy(self.diva)
        plan['waves'][5]['heart']['moves'][0]['touch_cols'] = ['0:34,1:33,5:18']      # 99 hearts
        self.invalid(plan, 'slot 2 starts from')

    def test_h_a_bank_that_already_has_100_needs_no_steps(self):
        plan = sp.load(sp.PLANS / 'diva-hell.json')
        move = plan['waves'][6]['heart']['moves'][0]      # after 士道: 200/200/100
        self.assertEqual(move['hearts'], '200/200/100')
        self.assertEqual(play_sheet.launch_columns_ok(move, '5:90'), (True, None))
        self.assertEqual(play_sheet.launch_columns_ok(plan['waves'][6]['heart']['moves'][1], '5:90'), (False, 1))   # from 0/0/0 the same flag fires nothing

    def test_h_the_shipped_candidates_all_let_the_launch_slots_launch(self):
        plan = sp.load(sp.PLANS / 'diva-hell.json')
        for w in plan['waves']:
            for m in w['heart']['moves']:
                for cand in m.get('touch_cols', []):
                    self.assertEqual(play_sheet.launch_columns_ok(m, cand)[0], True, (w['wave'], cand))
        self.assertEqual(plan['waves'][3]['heart']['moves'][0]['touch_cols'][0], '0:34,1:34,5:22')
        self.assertEqual(plan['waves'][4]['heart']['moves'][1]['touch_cols'][0], '0:34,5:45')
        self.assertEqual(plan['waves'][6]['heart']['moves'][0]['touch_cols'][0], '5:90')

    def test_h_one_sheet_flag_cannot_serve_two_moves_so_the_sheet_has_none(self):
        """Round 4 Low: W5 `0:34,1:34,5:12` gave 十香 13 steps instead of 45 in move 2 (99 hearts less); W7 `0:34,1:34,5:18` is refused by the planner in move 1 (the cap). The sheet names no --touch-cols."""
        for n in (5, 7):
            plan = copy.deepcopy(self.diva)
            plan['waves'][n - 1]['sheet']['tool_notes']['flags'].append('--touch-cols=0:34,1:34,5:18')
            self.assertTrue(any(f'W{n}: the sheet flags carry --touch-cols' in p for p in self.problems(plan)), n)
        plan = copy.deepcopy(self.diva)
        plan['waves'][6]['heart']['moves'][1]['touch_cols'].append('5:90')    # the candidate itself is refused: slot 1 from 0/0/0
        with self.assertRaises(ValueError):
            sp.load(self.write(plan))

    def test_low_an_empty_flag_list_is_no_pass(self):
        for n in (4, 5, 6, 7, 1, 2, 3):
            plan = copy.deepcopy(self.diva)
            plan['waves'][n - 1]['sheet']['tool_notes']['flags'] = []
            found = self.problems(plan)
            self.assertTrue(any(f'W{n}: the heart moves are' in p and 'sheet flags' in p for p in found), (n, found))

    # ---- the stage reading
    def test_m_a_blocked_reading_is_refused(self):
        plan = sp.load(sp.PLANS / 'diva-hell.json')
        reading = self.reading(plan, {})
        reading['blocking'] = ['WAVE 4: the portrait row shows more enemies than are in view']
        self.assertTrue(any(p.startswith('the stage reading is BLOCKED') and 'WAVE 4' in p for p in play_sheet.entry_problems(plan, reading)))
        old = self.reading(plan, {})
        old['walk_flags'] = ['BLOCKING: the end of the wave list is not proven']      # a STAGE-INFO.json of an older walk: no `blocking`
        self.assertTrue(any('is BLOCKED' in p for p in play_sheet.entry_problems(plan, old)))
        cleared = self.reading(plan, {})
        cleared['blocking'] = []
        cleared['walk_flags'] = ['the block of RANDOM was cleared: the operator read this wave by hand (the enemies beyond the cut portrait row are NOT in the table)']
        self.assertEqual(play_sheet.entry_problems(plan, cleared), [])   # review 94 round 4: a cleared block must be able to reach ENTRY OK (RANDOM of 地獄級 has a cut 4th portrait: always blocked)
        notes = play_sheet.reading_notes(plan, cleared)
        self.assertEqual(len(notes), 1)
        self.assertIn('the block of RANDOM was cleared', notes[0])
        self.assertIn('skills_read', notes[0])

    def test_m_a_cleared_random_block_gives_entry_ok_and_names_the_wave_on_the_command_line(self):
        plan = sp.load(sp.PLANS / 'diva-hell.json')
        for flag in ('the block of RANDOM is cleared: the operator read this wave by hand',
                     'the block of RANDOM was cleared: the operator read this wave by hand (the enemies beyond the cut portrait row are NOT in the table)'):   # clear_block and the line after --resume
            reading = self.reading(plan, {})
            reading['blocking'] = []
            reading['walk_flags'] = [flag]
            path = self.dir / 'r.json'
            path.write_text(json.dumps(reading), encoding='utf-8')
            code, text = run(['check', 'diva-hell', '--entry', '--stage-info', str(path)])
            self.assertEqual(code, 0, text[-400:])
            self.assertIn('NOTE: the block of RANDOM was cleared', text)
            self.assertIn('ENTRY OK', text)
        reading['blocking'] = ['WAVE 4: the portrait row shows more enemies']     # another block: still refused
        path.write_text(json.dumps(reading), encoding='utf-8')
        self.assertEqual(run(['check', 'diva-hell', '--entry', '--stage-info', str(path)])[0], 1)

    def test_m_the_forms_that_the_reader_writes_are_accepted_with_a_note(self):
        """Review 94 round 4 M: the reader writes 回復倒, 深淵-進場300%, 噗血屠刀90%, ≥29連盾 (recorded frames of the reading of 地獄級: e1793, d07, k0) and cannot repair them. The mechanics carry them as ocr_forms."""
        plan = sp.load(sp.PLANS / 'diva-hell.json')
        reading = self.reading(plan, {6: ['深淵-進場300%', '噗血屠刀90%'], 7: ['回復倒', '≥29連盾']})
        self.assertEqual(play_sheet.entry_problems(plan, reading), [])
        notes = play_sheet.reading_notes(plan, reading)
        self.assertEqual(len(notes), 4)
        self.assertTrue(all('look at the crop' in n for n in notes))
        # a form that is not listed is refused, also one glyph off a listed title: 噗 is an OCR form, 暰 is not
        self.assertEqual(len(play_sheet.entry_problems(plan, self.reading(plan, {6: ['暰血屠刀90%']}))), 1)

    def test_m_w2_bar_2_has_the_first_attack_line(self):
        plan = sp.load(sp.PLANS / 'diva-hell.json')
        self.assertIn('首攻 CD1', plan['waves'][1]['heart']['bars'][1]['skills'])
        self.assertIn('首攻 CD1', plan['waves'][1]['sheet']['skills_read'])
        self.assertEqual(play_sheet.entry_problems(plan, self.reading(plan, {2: ['首攻CD1']})), [])

    def test_low_a_row_without_enemies_and_a_odd_label_are_refused_cleanly(self):
        plan = sp.load(sp.PLANS / 'diva-hell.json')
        reading = self.reading(plan, {})
        reading['waves'][3]['enemies'] = []
        self.assertTrue(any('with no enemy read' in p for p in play_sheet.entry_problems(plan, reading)))
        reading = self.reading(plan, {}, extra=('WAVE X',))
        self.assertIn('the stage reading has a row `WAVE X` that no wave of the plan has', play_sheet.entry_problems(plan, reading))

    def test_low_w7_has_one_hp_number_in_the_print(self):
        plan = sp.load(sp.PLANS / 'diva-hell.json')
        self.assertEqual(plan['waves'][6]['min_hp_percent'], 35)
        self.assertTrue(any('FIRST move of bar 1' in s and '60%' in s for s in plan['waves'][6]['heart']['stop']))

    def test_m_a_reading_with_a_missing_row_or_a_foreign_row_is_refused(self):
        plan = sp.load(sp.PLANS / 'diva-hell.json')
        found = play_sheet.entry_problems(plan, self.reading(plan, {}, drop=(4, 5)))
        self.assertIn('W4: the stage reading has no row for this wave', found)
        self.assertIn('W5: the stage reading has no row for this wave', found)
        found = play_sheet.entry_problems(plan, self.reading(plan, {}, extra=('WAVE 9', 'EXTRA')))
        self.assertIn('the stage reading has a row `WAVE 9` that no wave of the plan has', found)
        self.assertIn('the stage reading has a row `EXTRA` that no wave of the plan has', found)
        self.assertEqual(play_sheet.entry_problems(plan, self.reading(plan, {})), [])

    def test_m_a_file_that_is_no_reading_is_refused_cleanly(self):
        plan = sp.load(sp.PLANS / 'diva-hell.json')
        for bad in ([], {}, {'waves': []}, {'waves': 'x'}, 5):
            with self.subTest(bad=bad):
                found = play_sheet.entry_problems(plan, bad)
                self.assertEqual(found[0], 'the stage reading has no waves: it is not a STAGE-INFO.json of stage_info.py')
        for text in ('[]', '{}'):
            path = self.dir / 'r.json'
            path.write_text(text, encoding='utf-8')
            self.assertEqual(run(['check', 'diva-hell', '--entry', '--stage-info', str(path)])[0], 1)

    def test_m_the_titles_are_compared_one_to_one_not_as_a_part_of_a_longer_text(self):
        """Review 94 round 3 Low: a new 【反擊】 on W3 was covered by `首消 23 粒數盾 - 反擊`."""
        plan = sp.load(sp.PLANS / 'diva-hell.json')
        found = play_sheet.entry_problems(plan, self.reading(plan, {3: ['反擊']}))
        self.assertEqual(len(found), 1)
        self.assertTrue(found[0].startswith('W3: the stage reading shows the skill `反擊` and no mechanic of the sheet covers it (covers or skills_read must carry the title as the phone shows it'), found)
        self.assertEqual(play_sheet.entry_problems(plan, self.reading(plan, {3: ['首消 23 粒數盾 - 反擊', '隱身', '魂暈']})), [])   # blanks and brackets do not count

    def test_m_the_shipped_diva_plan_passes_with_the_titles_of_the_phone(self):
        """The titles of diva/STAGE-INFO.md (the reading of 2026-12-15, OCR checked on the frame) as a stand-in reading: the shipped plan must not stop at the entry on them."""
        plan = sp.load(sp.PLANS / 'diva-hell.json')
        phone = {1: ['攻前盾', '暗連擊零化', '符石轉暗', '無法控制'],
                 2: ['20 次受擊護盾 - 暗', '減傷抗性 - 首消符石種類', '反擊', '防禦崩壞', '全版消除盾', '符石轉換', '首消 ≥10 組屬性符石盾'],
                 3: ['隱身', '首消 23 粒數盾 - 反擊', '消暗禁咒', '無法控制'],
                 4: ['能力繼承', '全消光盾', '反首消暗符石盾 - 反擊', '防禦崩壞'],
                 5: ['起結有序 - 光', '首消不同種類盾 - 5 組 - 心符石通用', '轉化符石技能無效', '愈攻愈強'],
                 6: ['深淵滅 - 進場 300%', '暗之佑律', '嗜血屠刀 90%', '無法控制'],
                 7: ['力的印記 - 暗', '反首消光符石盾 - 反擊', '回復顛倒', '無法控制', '首攻 CD1', '首消相同種類盾 - 5 組 - 心符石通用', '消光禁咒', '≥29 連擊盾']}
        self.assertEqual(play_sheet.entry_problems(plan, self.reading(plan, phone)), [])

    def test_m_the_command_says_which_readings_it_refused(self):
        plan = sp.load(sp.PLANS / 'diva-hell.json')
        data = self.reading(plan, {}, drop=(4,))
        data['blocking'] = ['WAVE 3: x']
        path = self.dir / 'r.json'
        path.write_text(json.dumps(data), encoding='utf-8')
        code, text = run(['check', 'diva-hell', '--entry', '--stage-info', str(path)])
        self.assertEqual(code, 1)
        self.assertIn('the stage reading is BLOCKED', text)
        self.assertIn('W4: the stage reading has no row for this wave', text)
        self.assertNotIn('ENTRY OK', text)

    # ---- the facts and the HP rules
    def test_m_a_w6_kill_in_one_move_has_a_rule_that_can_be_used(self):
        plan = sp.load(sp.PLANS / 'diva-hell.json')
        rule = next(d['rule'] for d in plan['waves'][5]['sheet']['decisions'] if d['case'] == 'other')
        self.assertIn('no heal', rule)                  # BOSS bar 1 punishes Hearts (回復顛倒): the old rule said heal first
        self.assertNotIn('heal first', rule)
        self.assertIn('60.0%', rule)                    # run 6 entered the BOSS at 60.0% and cleared
        hp = next(d['rule'] for d in plan['waves'][6]['sheet']['decisions'] if d['case'] == 'hp_limit')
        self.assertIn('FIRST move', hp)
        self.assertIn('38.5%', hp)                      # run 6: the attack of bar 1 between its moves
        self.assertIn('No Hearts on bar 1', hp)

    def test_low_the_stealth_line_has_its_own_evidence(self):
        plan = sp.load(sp.PLANS / 'diva-hell.json')
        w3 = plan['waves'][2]['sheet']['mechanics']
        stealth = next(m for m in w3 if m['id'] == 'stealth')
        self.assertEqual(stealth['evidence']['kind'], 'free-stage')
        self.assertIn('S3 m343', stealth['evidence']['where'])
        other = next(m for m in w3 if m['id'] == 'other-lines')
        self.assertNotIn('隱身', other['covers'])
        self.assertIn('魂暈', other['covers'])

    def test_low_agents_skill_and_lessons_agree_on_the_stage_flag(self):
        root = Path(__file__).resolve().parents[4]
        for name in ('AGENTS.md', '.agents/skills/tos-phone-tour/SKILL.md', '.agents/skills/tos-phone-tour/LESSONS.md'):
            text = (root / name).read_text(encoding='utf-8')
            self.assertTrue('--stage-info' in text, name)


class Round6(Plans):
    """Review 94 round 5 (the last Medium): the reader joins badge text to a title and writes wrong end brackets; the shipped plan must pass on those forms."""
    reading = staticmethod(Round3.reading)

    def test_the_title_core_is_the_text_inside_the_first_bracket_pair(self):
        for raw, core in (('【≥29連盾】≥29', '≥29連盾'), ('【回復倒〗', '回復倒'), ('【首攻 CD1】', '首攻CD1'), ('【無法控制', '無法控制'), ('無法控制', '無法控制'), ('  【全版消除盾】  ', '全版消除盾')):
            self.assertEqual(play_sheet.title_core(raw), core, raw)

    def test_the_view_of_boss_bar_2_as_the_reader_writes_it_passes(self):
        """k0..k3 of the reading of 地獄級: `【≥29連盾】≥29` (the badge `≥29 COM` joined to the title). Before: ENTRY REFUSED with one line for W7."""
        plan = sp.load(sp.PLANS / 'diva-hell.json')
        reading = self.reading(plan, {})
        reading['waves'][6]['enemies'][0]['bars'][0]['skills'] = [dict(title='【≥29連盾】≥29'), dict(title='【回復倒〗'), dict(title='【首攻CD1】')]
        self.assertEqual(play_sheet.entry_problems(plan, reading), [])
        self.assertEqual(len(play_sheet.reading_notes(plan, reading)), 2)       # the two OCR forms: look at the crop

    def test_a_wrong_form_is_still_refused_and_the_line_names_ocr_forms(self):
        plan = sp.load(sp.PLANS / 'diva-hell.json')
        reading = self.reading(plan, {})
        reading['waves'][6]['enemies'][0]['bars'][0]['skills'] = [dict(title='【≥30連盾】≥30')]
        found = play_sheet.entry_problems(plan, reading)
        self.assertEqual(len(found), 1)
        self.assertIn('ocr_forms', found[0])

    def test_the_right_enemy_of_w4_may_show_the_mirror_title(self):
        plan = sp.load(sp.PLANS / 'diva-hell.json')
        self.assertEqual(play_sheet.entry_problems(plan, self.reading(plan, {4: ['反首消光符石盾 - 反擊', '全消暗盾']})), [])


if __name__ == '__main__':
    unittest.main()
