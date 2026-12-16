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
        self.invalid(plan, 'belong to the method launch')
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


if __name__ == '__main__':
    unittest.main()
