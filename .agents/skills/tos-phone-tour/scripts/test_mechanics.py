"""Work order 75: the rule side of five enemy mechanics (mechanics.py), their plan field, the turn.py hooks and the plan_rule STATUS text.

Constructed boards and the quoted rule texts only: no saved frame shows any of the five mechanics (see docs/game/mechanics-plan.md).
"""
import copy
import json
import os
from pathlib import Path
import random
import subprocess as sp
import tempfile
import unittest
from contextlib import redirect_stderr
from io import StringIO
from unittest.mock import patch

import mechanics as mech
import stage_plan
import test_turn as tt   # the fake device of the turn tests (a module, so that its tests are not collected twice)
import turn

ROOT = turn.PHONE.parent
LETTERS = 'wfgldh'


def plan_copy(tmp, mutate, kind='pve'):
    """A copy of the penance plan whose wave 1 is plain (no skills, no solver keys), changed by MUTATE(wave)."""
    plan = json.loads((stage_plan.PLANS / 'penance.json').read_text(encoding='utf-8-sig'))
    plan['kind'] = kind
    wave = plan['waves'][0]
    wave.update(skills=[], solver={}, note='Plain wave for a test of the mechanics field.')
    plan['defaults'] = {}
    mutate(wave)
    path = Path(tmp) / 'plan.json'
    path.write_text(json.dumps(plan), encoding='utf-8')
    return path


def node_board(types):
    return [LETTERS.index(c) for c in types]


class Schema(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def load(self, **mechanics):
        return stage_plan.load(plan_copy(self.tmp.name, lambda w: w.update(mechanics=mechanics)))

    def refuse(self, text, mutate=None, **mechanics):
        def change(w):
            w['mechanics'] = mechanics
            if mutate: mutate(w)
        with self.assertRaises(ValueError) as caught:
            stage_plan.load(plan_copy(self.tmp.name, change))
        self.assertIn(text, str(caught.exception))

    def test_shipped_plans_have_no_mechanics_and_the_schema_file_is_current(self):
        for path in stage_plan.PLANS.glob('*.json'):
            plan = stage_plan.load(path)
            self.assertTrue(all('mechanics' not in w for w in plan['waves']), path.name)
        schema = json.loads((stage_plan.PLANS / 'schema/stage-plan.json').read_bytes()); schema.pop('$schema')
        self.assertEqual(schema, stage_plan.SCHEMA)
        self.assertIn('mechanics', stage_plan.SCHEMA['properties']['waves']['items']['properties'])
        self.assertNotIn('mechanics', stage_plan.SCHEMA['properties']['waves']['items']['required'])

    def test_every_mechanic_has_a_valid_form(self):
        self.load(**{'l-shield': {'groups': 3}})
        self.load(**{'l-shield': {'groups': 2, 'colour': 'g'}})
        for shape in 'LT+':   # issue #192
            self.load(**{'l-shield': {'groups': 1, 'shape': shape}})
        self.load(**{'l-shield': {'groups': 3, 'shape': 'T', 'colour': 'light'}})
        self.load(aura={'kind': 'cold', 'layers': 10, 'mark': 'g'})
        self.load(aura={'kind': 'yang', 'layers': 5, 'mark': 'dark'})
        self.load(aura={'kind': 'thunder', 'layers': 5, 'mark': 'd', 'survival': 'every member has more than 2,000,000 HP'})
        self.load(aura={'kind': 'flame', 'layers': 15, 'mark': 'w'})
        self.load(replace={'colour': 'd'}, **{'l-shield': {'groups': 3}})   # the stage of 7281 + 光之佑律: an estimate beside a target
        self.load(replace={'colour': 'random'})
        self.load(spirit={'size': 3, 'colour': 'any', 'drain': 1})
        self.load(flow={'scene': 10922})
        self.load(flow={'required': 'water'})

    def test_refusals(self):
        self.refuse('empty')
        self.refuse('missing or unknown field', **{'l-shield': {'groups': 3, 'form': 'T'}})
        for shape in ('t', 'X', '', '十'):
            self.refuse('invalid type or value', **{'l-shield': {'groups': 1, 'shape': shape}})
        self.refuse('outside range', **{'l-shield': {'groups': 4}})
        self.refuse('one solver target per wave', **{'l-shield': {'groups': 3}}, spirit={'size': 3, 'colour': 'any', 'drain': 1})
        self.refuse('solved alone', mutate=lambda w: w.update(solver={'first-combos': '5+'}), **{'l-shield': {'groups': 3}})
        self.refuse('5, 10, 15', aura={'kind': 'cold', 'layers': 7, 'mark': 'g'})
        self.refuse('survival', aura={'kind': 'thunder', 'layers': 5, 'mark': 'd'})
        self.refuse('survival belongs to the thunder', aura={'kind': 'cold', 'layers': 5, 'mark': 'g', 'survival': 'x'})
        self.refuse('binds every member', mutate=lambda w: w.update(mode='agent', skills_to_use=['skill 1']), aura={'kind': 'yin', 'layers': 5, 'mark': 'l'})
        self.refuse('solved alone', mutate=lambda w: w.update(solver={'first-wave-no': 'g'}), aura={'kind': 'cold', 'layers': 5, 'mark': 'g'})
        self.refuse('spirit and aura', spirit={'size': 3, 'colour': 'any', 'drain': 1}, aura={'kind': 'flame', 'layers': 5, 'mark': 'g'})
        self.refuse('flow needs scene or required', flow={})
        self.refuse('need mode agent', flow={'scene': 10922, 'casts': ['water']})
        self.refuse('outside range', flow={'scene': 10921})
        self.refuse('invalid text', replace={'colour': 'purple'})

    def test_casts_after_wave_one_need_the_start_flow(self):
        """Review 75 M1: 「若場上已存有脈流時則不變」: the flow of an earlier wave can still be on, so wave 2 or later must name the start flow."""
        def two_waves(flow):
            def change(w):
                w.update(mode='agent', note='Cast.', mechanics={'flow': flow})
            plan = json.loads(plan_copy(self.tmp.name, lambda w: None).read_text(encoding='utf-8'))
            plan['waves'] = plan['waves'][:1]
            second = json.loads(json.dumps(plan['waves'][0])); second['wave'] = 2
            change(second)
            plan['waves'].append(second)
            path = Path(self.tmp.name) / 'two.json'
            path.write_text(json.dumps(plan), encoding='utf-8')
            return path
        with self.assertRaises(ValueError) as caught:
            stage_plan.load(two_waves({'scene': 10922, 'casts': ['water']}))
        self.assertIn('need flow.start', str(caught.exception))
        loaded = stage_plan.load(two_waves({'scene': 10922, 'casts': ['water'], 'start': 'water'}))
        self.assertIn('start flow water', stage_plan.handoff(loaded, loaded['waves'][1]))
        with self.assertRaises(ValueError) as caught:   # a Fire flow is on: a Water member cannot cast first
            stage_plan.load(two_waves({'scene': 10922, 'casts': ['water'], 'start': 'fire'}))
        self.assertIn('cannot cast while the flow is fire', str(caught.exception))
        with self.assertRaises(ValueError):   # start without casts
            stage_plan.load(two_waves({'scene': 10922, 'start': 'water'}))
        # the first wave starts white (a flow is added on entry when none exists)
        self.assertEqual(stage_plan.load(plan_copy(self.tmp.name, lambda w: w.update(mode='agent', mechanics={'flow': {'scene': 10922, 'casts': ['water']}})))['waves'][0]['mode'], 'agent')

    def test_arena_plans_do_not_take_the_field(self):
        with self.assertRaises(ValueError) as caught:
            stage_plan.load(plan_copy(self.tmp.name, lambda w: w.update(mechanics={'replace': {'colour': 'd'}}), kind='arena'))
        self.assertIn('arena', str(caught.exception))

    def test_a_handoff_line_names_the_rules(self):
        def agent(w):
            w.update(mode='agent', note='Cast first.', mechanics={'flow': {'scene': 10926, 'casts': ['water', 'fire']}})
        plan = stage_plan.load(plan_copy(self.tmp.name, agent))
        text = stage_plan.handoff(plan, plan['waves'][0])
        self.assertIn('[mechanics: flow WS10926 脈流 - 五屬; start flow white (read the field flow before the first cast); casts water: white->fire, fire: fire->wood', text)


class FlowRules(unittest.TestCase):
    def test_white_is_neutral_and_other_flows_allow_their_attribute_only(self):
        self.assertTrue(all(mech.may_cast('white', a) for a in mech.ATTRS))
        self.assertTrue(mech.may_cast('fire', 'fire'))
        self.assertFalse(mech.may_cast('fire', 'water'))
        self.assertFalse(mech.may_cast('light', 'dark'))

    def test_ws10922_the_flow_becomes_the_attribute_of_the_caster(self):
        for a in mech.ATTRS:
            self.assertEqual(mech.flow_after(10922, 'white', a), (a, 'text'))

    def test_ws10923_and_10927_are_not_predictable(self):
        self.assertEqual(mech.flow_after(10923, 'white', 'water')[1], 'unknown')
        self.assertEqual(mech.flow_after(10927, 'water', 'water')[1], 'unknown')
        with self.assertRaises(ValueError):
            mech.flow_plan(10923, ['water', 'water'])   # the second cast follows a flow that is not known
        self.assertEqual(len(mech.flow_plan(10923, ['water'])), 1)

    def test_ws10924_and_10925_follow_the_counter_rule(self):
        self.assertEqual(mech.flow_after(10924, 'white', 'light')[0], 'water')
        self.assertEqual(mech.flow_after(10924, 'white', 'dark')[0], 'water')
        self.assertEqual([mech.flow_after(10924, 'white', a)[0] for a in ('water', 'fire', 'wood')], ['fire', 'wood', 'water'])
        self.assertEqual([mech.flow_after(10925, 'white', a)[0] for a in ('water', 'fire', 'wood')], ['light'] * 3)
        self.assertEqual([mech.flow_after(10925, 'white', a)[0] for a in ('light', 'dark')], ['dark', 'light'])
        self.assertEqual(mech.flow_after(10924, 'fire', 'fire'), ('wood', 'inferred'))   # not from white: the formula of the text is applied, marked inferred

    def test_ws10926_rotates_through_the_five_attributes(self):
        self.assertEqual([mech.flow_after(10926, 'white', a)[0] for a in mech.ATTRS], ['fire', 'wood', 'light', 'dark', 'water'])
        steps = mech.flow_plan(10926, ['water', 'fire', 'wood'])
        self.assertEqual([(s[1], s[2]) for s in steps], [('white', 'fire'), ('fire', 'wood'), ('wood', 'light')])
        with self.assertRaises(ValueError):
            mech.flow_plan(10926, ['water', 'water'])   # after the first cast the flow is Fire: a Water member cannot cast

    def test_required_flow(self):
        self.assertTrue(mech.required_ok('water', 'water'))
        self.assertFalse(mech.required_ok('water', 'white'))
        self.assertTrue(mech.required_ok('non-white', 'dark'))
        self.assertFalse(mech.required_ok('non-white', 'white'))


class Readings(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(mech.parse_read('layers=7,marked=8'), dict(layers=7, marked=8))
        self.assertEqual(mech.parse_read('flow=water,attacks=1,survives=yes'), dict(flow='water', attacks=1, survives='yes'))
        self.assertEqual(mech.parse_read(None), {})
        for bad in ['layers', 'layers=x', 'layers=100', 'marked=31', 'flow=purple', 'survives=no', 'layers=1,layers=2', 'colour=w', 'Layers=3', 'layers=1 marked=2']:
            with self.assertRaises(ValueError, msg=bad):
                mech.parse_read(bad)


def aura(kind, mark='g', layers=10, **extra):
    return {'aura': dict(kind=kind, layers=layers, mark=mark, **extra)}


BOARD = [c for c in 'wgfldh' * 5]   # 5 of each colour; labels are made from it


def labels_of(types):
    return [mech.NAMES[t] for t in types]


class TurnRules(unittest.TestCase):
    def test_cold_aura_asks_for_the_marked_colour_in_the_first_batch(self):
        board = labels_of('ggggg' + 'fwld' * 6 + 'f')
        self.assertEqual(board.count('Wood'), 5)
        t = mech.prepare(aura('cold'), dict(layers=7, marked=5), board)
        self.assertEqual(t.flags, ['--colour-runes=g,5'])   # min(layers 7, marked 5)
        self.assertEqual(t.drop, ('beam', 'max-path'))
        self.assertIn('aura(cold,layers=7,marked=5,target=g>=5,first_batch_only)', t.rules)

    def test_the_target_is_capped_by_the_layers(self):
        board = labels_of('g' * 8 + 'fwld' * 5 + 'hh')
        t = mech.prepare(aura('cold'), dict(layers=3, marked=8), board)
        self.assertEqual(t.flags, ['--colour-runes=g,3'])

    def test_missing_reading_is_a_handoff_that_says_what_to_read(self):
        with self.assertRaises(mech.Handoff) as caught:
            mech.prepare(aura('cold'), {})
        text = str(caught.exception)
        self.assertTrue(text.startswith('aura:read:'), text)
        self.assertIn('layers=', text); self.assertIn('marked=', text); self.assertIn('寒之氣', text)
        self.assertIn('--max-turns 1 --mech-read', text)

    def test_a_marked_count_that_differs_from_the_board_is_a_handoff(self):
        board = labels_of('ggfwld' * 5)
        with self.assertRaises(mech.Handoff) as caught:
            mech.prepare(aura('cold'), dict(layers=5, marked=4), board)
        self.assertIn('marked_differs_from_board', str(caught.exception))

    def test_no_layers_or_no_marks_means_no_target(self):
        board = labels_of('ggggg' + 'fwld' * 6 + 'f')
        for read in (dict(layers=0, marked=5), dict(layers=5, marked=0)):
            board_here = board if read['marked'] else labels_of('fwld' * 7 + 'ff')
            t = mech.prepare(aura('yin', mark='g'), read, board_here)
            self.assertEqual(t.flags, [])
            self.assertIn('no_target', t.rules[0])

    def test_thunder_needs_the_survival_reading(self):
        board = labels_of('ggfwld' * 5)
        m = aura('thunder', survival='all five members above 2,000,000 HP')
        with self.assertRaises(mech.Handoff) as caught:
            mech.prepare(m, dict(layers=5, marked=10), board)
        self.assertIn('survives=', str(caught.exception))
        self.assertIn('all five members above 2,000,000 HP', str(caught.exception))
        t = mech.prepare(m, dict(layers=5, marked=10, survives='yes'), board)
        self.assertEqual(t.flags, ['--colour-runes=g,5'])

    def test_flame_is_played_only_after_the_aura_is_gone(self):
        with self.assertRaises(mech.Handoff) as caught:
            mech.prepare(aura('flame'), dict(layers=5))
        self.assertIn('flame_kill_risk', str(caught.exception))
        t = mech.prepare(aura('flame'), dict(layers=0))
        self.assertEqual(t.flags, [])

    def test_l_shield_flags(self):
        self.assertEqual(mech.prepare({'l-shield': {'groups': 3}}, {}).flags, ['--l-groups=3'])
        self.assertEqual(mech.prepare({'l-shield': {'groups': 2, 'colour': 'wood'}}, {}).flags, ['--l-groups=2,g'])
        self.assertEqual(mech.prepare({'l-shield': {'groups': 3}}, {}).drop, ('beam', 'max-path'))

    def test_the_shape_of_the_shield(self):
        """Issue #192: L is the default and its call and its texts stay byte for byte; T and + go to --shape-groups."""
        plain, named = (mech.prepare({'l-shield': shield}, {}) for shield in ({'groups': 2, 'colour': 'd'}, {'groups': 2, 'colour': 'd', 'shape': 'L'}))
        self.assertEqual((plain.flags, plain.rules), (['--l-groups=2,d'], ['l-shield(groups>=2,Dark,first_batch_only,L=3+3_arms)']))
        self.assertEqual((named.flags, named.rules), (plain.flags, plain.rules))
        t = mech.prepare({'l-shield': {'groups': 2, 'shape': 'T'}}, {})
        self.assertEqual((t.flags, t.rules, t.target, t.drop), (['--shape-groups=T,2'], ['l-shield(shape=T,groups>=2,first_batch_only)'], 'l-shield', ('beam', 'max-path')))
        self.assertEqual(mech.prepare({'l-shield': {'groups': 1, 'shape': '+', 'colour': 'light'}}, {}).flags, ['--shape-groups=+,1,l'])
        for shield, shown in (({'groups': 2}, 'l-shield]'), ({'groups': 2, 'shape': 'L'}, 'l-shield]'), ({'groups': 2, 'shape': 'T'}, 'l-shield T]')):
            self.assertTrue(mech.note(dict(mechanics={'l-shield': shield})).endswith(shown), shield)

    def test_required_flow_stops_a_drag_that_cannot_damage(self):
        m = {'flow': {'required': 'water', 'scene': 10922}}
        with self.assertRaises(mech.Handoff) as caught:
            mech.prepare(m, {})
        self.assertTrue(str(caught.exception).startswith('flow:read:'))
        with self.assertRaises(mech.Handoff) as caught:
            mech.prepare(m, dict(flow='white'))
        self.assertIn('required_flow_not_matching', str(caught.exception))
        t = mech.prepare(m, dict(flow='water'))
        self.assertEqual(t.flags, [])
        self.assertEqual(t.rules, ['flow(required=water,now=water,ok,WS10922,drag_unrestricted)'])

    def test_spirit_forecast(self):
        m = {'spirit': {'size': 3, 'colour': 'g', 'drain': 2}}
        t = mech.prepare(m, dict(layers=3, attacks=1))
        self.assertEqual(t.flags, ['--squares=3,g'])
        with self.assertRaises(mech.Handoff) as caught:
            mech.prepare(m, dict(layers=1, attacks=1))   # 1 + 1 earned - 2 = 0: not relied on
        self.assertIn('forecast_zero', str(caught.exception))
        with self.assertRaises(mech.Handoff):
            mech.prepare(m, dict(layers=3))
        self.assertEqual(mech.prepare({'spirit': {'size': 4, 'colour': 'any', 'drain': 1}}, dict(layers=0, attacks=0)).flags, ['--squares=4,a'])

    def test_a_wave_without_the_field_is_not_touched(self):
        self.assertEqual(mech.rule_suffix({}), '')
        self.assertEqual(mech.rule_suffix({'plan_rule': 'a(b)'}), ' plan_rule=a(b)')


def solved_l(colour='w'):
    """A board whose first batch holds one Water L at the top left; the route is empty (a check of the verifier, not of a drag)."""
    types = list('fgfgfg' 'gfgfgf' 'fgfgfg' 'gfgfgf' 'fgfgfg')
    for i in (0, 6, 12, 13, 14):
        types[i] = colour
    return types


class Verifier(unittest.TestCase):
    """Turn.check replays the route on the labels and compares with the log of the solver."""

    def run_check(self, mechanics, reading, types, path, log):
        turn_ = mech.prepare(mechanics, reading, labels_of(types))
        return turn_.check(path, labels_of(types), log, {})

    def test_l_shield_is_verified_by_an_independent_replay(self):
        types = solved_l(); types[0], types[1] = types[1], types[0]   # the Water of (0,0) sits at (1,0): one drag puts it back
        path = [(1, 0), (0, 0)]
        with self.assertRaises(mech.Handoff) as caught:   # one L only: three needed (the log says ok, the replay decides)
            self.run_check({'l-shield': {'groups': 3}}, {}, types, path, '[TOS] L_GROUPS_RESULT=1/3 ok\n')
        self.assertIn('l-shield:plan_unverified', str(caught.exception))
        rules = self.run_check({'l-shield': {'groups': 1}}, {}, types, path, '[TOS] L_GROUPS_RESULT=1/1 ok\n')
        self.assertEqual(rules, ['l-shield(groups=1/1,first_batch_only,ok)'])

    def test_a_t_and_a_plus_are_verified_by_the_same_replay(self):
        """Issue #192. The first batch has a T of Water and a + of Light."""
        path, log = [(3, 0), (2, 0)], '[TOS] SHAPE_GROUPS_RESULT={}/1 ok\n'
        types = mech.replay(list('wwwfgd' 'fwgdhf' 'dwhflg' 'gfdlll' 'hgfdlh'), path[::-1])
        self.assertEqual([len(mech.shape_groups(mech.replay(types, path), mech.FIVES[shape])) for shape in 'LT+'], [0, 1, 1])
        for shape, colour in (('T', 'water'), ('+', 'light')):
            shield = {'groups': 1, 'shape': shape}
            self.assertEqual(self.run_check({'l-shield': shield}, {}, types, path, log.format(1)), [f'l-shield(shape={shape},groups=1/1,first_batch_only,ok)'])
            self.run_check({'l-shield': dict(shield, colour=colour)}, {}, types, path, log.format(1))
            for wrong, text in ((dict(shield, colour='dark'), log.format(1)), (dict(shield, groups=2), log.format(1)), (shield, log.format(2)), (shield, log.format(1).replace('SHAPE', 'L')), (shield, '')):
                with self.assertRaises(mech.Handoff) as caught:
                    self.run_check({'l-shield': wrong}, {}, types, path, text)
                self.assertIn('l-shield:plan_unverified', str(caught.exception))

    def test_a_log_that_claims_more_than_the_replay_shows_is_refused(self):
        types = solved_l(); types[0], types[1] = types[1], types[0]
        with self.assertRaises(mech.Handoff):
            self.run_check({'l-shield': {'groups': 1}}, {}, types, [(1, 0), (2, 0)], '[TOS] L_GROUPS_RESULT=1/1 ok\n')   # this route does not make the L

    def test_replace_estimate_beside_the_l_shield(self):
        types = solved_l(); types[0], types[1] = types[1], types[0]
        rules = self.run_check({'l-shield': {'groups': 1}, 'replace': {'colour': 'd'}}, {}, types, [(1, 0), (0, 0)], '[TOS] L_GROUPS_RESULT=1/1 ok\n')
        self.assertEqual(rules[0], 'l-shield(groups=1/1,first_batch_only,ok)')
        self.assertTrue(rules[1].startswith('replace(colour=Dark,first=1,second_batch_est='), rules[1])
        self.assertIn('assumes_top_cells_filled_with_Dark,unverified', rules[1])
        random_rule = self.run_check({'l-shield': {'groups': 1}, 'replace': {'colour': 'random'}}, {}, types, [(1, 0), (0, 0)], '[TOS] L_GROUPS_RESULT=1/1 ok\n')
        self.assertEqual(random_rule[1], 'replace(random,no_estimate)')

    def test_aura_count_must_agree_with_the_log(self):
        types = list('wwwfgl' 'fgldhf' 'gldhfg' 'ldhfgl' 'dhfgld')
        m = aura('cold', mark='w', layers=5)
        rules = self.run_check(m, dict(layers=5, marked=3), types, [(5, 4), (4, 4)], '[TOS] COLOUR_RUNES_RESULT=Water:3/3 ok\n')
        self.assertTrue(rules[0].endswith('[plan=3]'), rules)
        with self.assertRaises(mech.Handoff):
            self.run_check(m, dict(layers=5, marked=3), types, [(5, 4), (4, 4)], '[TOS] COLOUR_RUNES_RESULT=Water:4/3 ok\n')

    def test_spirit_counter(self):
        types = list('fgfgfg' 'gfgfgf' 'fgfgfg' 'gfgfgf' 'fgfgfg')
        for y in range(3):
            for x in range(3):
                types[y * 6 + x] = 'w'
        types[2 * 6 + 2], types[2 * 6 + 3] = 'f', 'w'   # the Water of the square's corner (2,2) sits at (3,2): one swap closes the square
        m = {'spirit': {'size': 3, 'colour': 'w', 'drain': 2}}
        path = [(3, 2), (2, 2)]
        t = mech.prepare(m, dict(layers=4, attacks=1), labels_of(types))
        rules = t.check(path, labels_of(types), '[TOS] SQUARES_RESULT=1/1 ok\n', {})
        self.assertEqual(rules, ['spirit(size=3,earned=1,layers=4,attacks=1,drain=2,forecast=3,unverified_live)'])   # min(99, 4 + 1) - 1 x 2
        with self.assertRaises(mech.Handoff):   # a route that makes no square earns nothing: the log cannot say otherwise
            t.check([(5, 4), (4, 4)], labels_of(types), '[TOS] SQUARES_RESULT=1/1 ok\n', {})
        # forecast <= 0 after the plan: layers 1 + 1 earned - 1 x 2 = 0 is refused before the plan already
        with self.assertRaises(mech.Handoff):
            mech.prepare(m, dict(layers=1, attacks=1), labels_of(types))

    def test_record_gets_plan_rule(self):
        types = solved_l(); types[0], types[1] = types[1], types[0]
        record = {}
        mech.prepare({'l-shield': {'groups': 1}}, {}, labels_of(types)).check([(1, 0), (0, 0)], labels_of(types), '[TOS] L_GROUPS_RESULT=1/1 ok\n', record)
        self.assertEqual(record['plan_rule'], 'l-shield(groups=1/1,first_batch_only,ok)')


class Model(unittest.TestCase):
    """The Python first-batch model equals the model of algorithm.js (BoardSimulator.findComboGroups) on random boards."""

    def test_groups_and_shapes_agree_with_the_node_solver(self):
        rng = random.Random(75)
        boards = [[rng.randrange(3 if i % 2 else 4) for _ in range(30)] for i in range(300)]
        script = ("const M=require('./phone/mech-search.js');const b=JSON.parse(require('fs').readFileSync(0,'utf8'));"
                  "console.log(JSON.stringify(b.map(f=>({g:M.firstGroups(f).map(x=>[x.type,x.cells]),l:M.shapeGroups(f,'L').hits.map(h=>h.cells),"
                  "s:M.shapeGroups(f,'square3').hits.map(h=>h.cells)}))))")
        out = sp.run(['node', '-e', script], input=json.dumps(boards), capture_output=True, text=True, cwd=ROOT, check=True).stdout
        for flat, node in zip(boards, json.loads(out)):
            types = [LETTERS[c] for c in flat]
            mine = sorted((LETTERS.index(c), cells) for c, cells in mech.first_groups(types))
            self.assertEqual(mine, sorted(map(tuple, node['g'])), flat)
            self.assertEqual(sorted(cells for _, cells in mech.l_groups(types)), sorted(node['l']))
            self.assertEqual(sorted(cells for _, cells in mech.square_groups(types, 3)), sorted(node['s']))
        self.assertTrue(any(json.loads(out)[i]['l'] for i in range(300)), 'the sample holds at least one L')

    def test_the_constructed_negatives(self):
        def board(cells, colour='w'):
            types = list('fgdhfg' 'gdhfgd' 'dhfgdh' 'hfgdhf' 'fgdhfg')
            for x, y in cells: types[y * 6 + x] = colour
            return types
        six = board([(0, 0), (0, 1), (0, 2), (0, 3), (1, 3), (2, 3)])
        self.assertEqual((len(mech.first_groups(six)), mech.l_groups(six)), (1, []))
        self.assertEqual(len(mech.l_groups(board([(0, 0), (0, 1), (0, 2), (1, 2), (2, 2)]))), 1)
        self.assertEqual(mech.l_groups(board([(0, 0), (1, 0), (2, 0), (1, 1), (1, 2)])), [])   # T
        cascade = [2, 0, 5, 5, 2, 0, 1, 5, 5, 2, 5, 0, 3, 3, 3, 2, 0, 4, 3, 5, 0, 0, 0, 4, 3, 5, 0, 4, 4, 4]   # test-mech.js: two Ls, the third after a cascade
        types = [LETTERS[c] for c in cascade]
        self.assertEqual(len(mech.l_groups(types)), 2)
        waves = mech.cascade(types, 'f')
        self.assertGreaterEqual(len(waves), 2)

    def test_cascade_estimate(self):
        types = list('wwwfgl' 'fgldhf' 'gldhfg' 'ldhfgl' 'dhfgld')
        self.assertEqual(mech.cascade(types), [1])
        waves = mech.cascade(types, 'd')
        self.assertEqual(waves[0], 1)
        self.assertEqual(mech.cascade(list('fgdhfg' 'gdhfgd' 'dhfgdh' 'hfgdhf' 'fgdhfg'), 'w'), [])


class Plans(unittest.TestCase):
    """options() and apply_wave: a wave that names a mechanic needs the operator's reading before any capture; no field, no change."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ref = Path(self.tmp.name) / 'ref.png'
        self.ref.write_bytes(b'x')

    def options(self, mutate, *extra):
        plan = plan_copy(self.tmp.name, mutate)
        return turn.options([self.tmp.name, '--plan', str(plan), '--wave', '1', '--wave-ref', str(self.ref), *extra])

    def test_no_field_no_change(self):
        a = self.options(lambda w: None)
        self.assertIsNone(a.mech)
        self.assertEqual(a.mech_read, {})

    def test_a_wave_with_an_aura_stops_before_any_device_access_and_says_what_to_read(self):
        with self.assertRaises(turn.Stop) as caught:
            self.options(lambda w: w.update(mechanics=aura('cold')))
        self.assertTrue(str(caught.exception).startswith('plan_handoff:aura:read:'), str(caught.exception))

    def test_with_the_reading_the_wave_goes_on(self):
        a = self.options(lambda w: w.update(mechanics=aura('cold')), '--mech-read', 'layers=5,marked=5')
        self.assertEqual(a.mech_read, dict(layers=5, marked=5))
        self.assertEqual(a.mech['aura']['kind'], 'cold')

    def test_a_reading_that_the_wave_does_not_need_is_refused(self):
        with self.assertRaises(turn.Stop) as caught:
            self.options(lambda w: w.update(mechanics={'l-shield': {'groups': 3}}), '--mech-read', 'layers=5')
        self.assertIn('mech_read_not_needed:layers', str(caught.exception))
        with self.assertRaises(turn.Stop) as caught:
            self.options(lambda w: None, '--mech-read', 'layers=5')
        self.assertIn('mech_read_without_mechanics', str(caught.exception))

    def test_a_reading_holds_for_one_move(self):
        with self.assertRaises(ValueError):
            self.options(lambda w: w.update(mechanics=aura('cold')), '--mech-read', 'layers=5,marked=5', '--max-turns', '2')
        with self.assertRaises(ValueError):
            turn.options([self.tmp.name, '--wave-ref', str(self.ref), '--mech-read', 'layers=5'])

    def test_the_l_shield_wave_needs_no_reading(self):
        a = self.options(lambda w: w.update(mechanics={'l-shield': {'groups': 3}}))
        self.assertEqual(a.mech, {'l-shield': {'groups': 3}})

    def test_solver_flags_of_a_mechanic_wave_have_no_combo_policy(self):
        flags = turn.solver_flags(['--l-groups=3'], 23, 23, True, {})
        self.assertNotIn('--combo-policy=auto', flags)
        self.assertEqual(flags, ['--l-groups=3', '--max-moves=23', '--ladder'])
        self.assertIn('--combo-policy=auto', turn.solver_flags([], 23, 23, True, {}))   # a wave without a field still gets the policy of work order 70


class FrameModes(unittest.TestCase):
    """The two frame modes of autospin.js (--turn-frame for turn.py, --spin-frame for spin.sh) accept the mechanic flags and plan on the real reader."""

    def frame_input(self):
        import cv2
        import numpy as np
        frame = np.full((1170, 540, 3), 45, np.uint8)
        frame[620:1070] = cv2.imread(str(turn.HERE / 'fixtures/turn-plain.png'))
        return turn.frame_input(frame)

    def run_node(self, *flags):
        return sp.run(['node', str(turn.PHONE / 'autospin.js'), *flags], input=self.frame_input(), capture_output=True, timeout=120, cwd=ROOT)

    def test_turn_frame_mode_plans_an_l_group_that_parse_plan_accepts(self):
        proc = self.run_node('--turn-frame', '--dry', '--raw-board-log', '--l-groups=1', '--max-moves=30', '--ladder')
        text = proc.stdout.decode('utf-8')
        self.assertEqual(proc.returncode, 0, text + proc.stderr.decode())
        path, labels = turn.parse_plan(0, text, 1)
        self.assertGreaterEqual(len(path), 2)
        self.assertEqual(labels, [turn.NAMES[c] for c in turn.PLAIN])   # the board the reader saw
        types = mech.types_of(labels)
        self.assertEqual(len(mech.l_groups(mech.replay(types, path))), 1)

    def test_spin_frame_mode_accepts_them_too(self):
        proc = self.run_node('--spin-frame', '--dry', '--raw-board-log', '--no-final', '--colour-runes=w,4', '--max-moves=30')
        text = proc.stdout.decode('utf-8')
        self.assertEqual(proc.returncode, 0, text + proc.stderr.decode())
        self.assertRegex(text, r'COLOUR_RUNES_RESULT=Water:\d+/4 ok')
        turn.parse_plan(0, text)

    def test_merge_with_work_order_74_keeps_both_flag_families(self):
        """Review 75 M2: the frame-mode whitelist takes the shield mark `d@` and --shield-rule of work order 74 AND the mechanic flags of 75."""
        source = (turn.PHONE / 'autospin.js').read_text(encoding='utf-8')
        self.assertIn('(?:#[1-3]?|@)?', source)
        self.assertIn('--shield-rule=', source)
        self.assertIn('l-groups|squares|colour-runes', source)
        for flags in (['--mark-cells=0,0:d@', '--shield-rule=clear_all'], ['--l-groups=1', '--max-moves=30']):
            proc = self.run_node('--turn-frame', '--dry', '--raw-board-log', *flags)
            self.assertNotIn('Use --turn-frame only', (proc.stdout + proc.stderr).decode('utf-8', 'replace'), flags)
        self.assertIn('--l-groups', turn.POLICY_PINS)
        self.assertTrue(hasattr(turn, 'shield_marks'))   # work order 74 is in the tree

    def test_other_targets_are_refused_in_frame_mode(self):
        proc = self.run_node('--turn-frame', '--dry', '--raw-board-log', '--l-groups=1', '--first-combos=5+')
        self.assertIn('ABORT=mech-combined', proc.stdout.decode('utf-8'))
        with self.assertRaises(Exception):
            turn.parse_plan(0, proc.stdout.decode('utf-8'))


class OneTurn(unittest.TestCase):
    """The loop: a wave with a mechanics field, the fake device of test_turn.py, the real mechanic search of the solver (node, no cache)."""
    setUp = tt.TurnTests.setUp
    next_board = tt.TurnTests.__dict__['next_board']
    cli = tt.TurnTests.cli
    plan_refs = tt.TurnTests.plan_refs

    def archived_hp(self, stage, old, new):
        old[596:620], new[596:620] = __import__('numpy').vsplit(turn.screen.read_frame(turn.HERE / 'fixtures/penance-hp.png'), 2)

    def prepare(self, mechanics, solver=None):
        def change(stage, old, new):
            self.archived_hp(stage, old, new)
            wave = stage['waves'][0]
            wave.update(skills=[], solver=solver or {}, mechanics=mechanics, note='A plain wave with a mechanics field.')
        return self.plan_refs(prepare=change)

    def board_log(self, flags):
        """The log that the mechanic search prints for the board of the test frame (the real node module on a board file)."""
        labels = turn.inspect_cells(self.frame, turn.atlas(), 20)
        names = {v: k for k, v in turn.NAMES.items()}
        board = Path(self.dir) / 'b.board'
        board.write_text('\n'.join(' '.join(names[labels[y * 6 + x]] for x in range(6)) for y in range(5)) + '\n')
        proc = tt.SUBPROCESS_RUN(['node', str(turn.PHONE / 'autospin.js'), '--board', str(board), '--dry', '--raw-board-log', *flags], capture_output=True, text=True)
        return labels, proc.stdout

    def run_wave(self, mechanics, flags, *extra, results=None):
        second = self.prepare(mechanics)
        self.frames = [self.frame, self.frame, second, second, self.frame]
        self.scan.side_effect = [dict(self.hud, hp=(205643, 205643))] + [dict(self.hud, hp=(197375, 205643))] * 3 + [dict(self.hud, result=True, hp=None, buttons=['返回選單'])]
        labels, text = self.board_log(flags)
        self.assertIn('RESULT', text, text)

        def solve(frame, flags_, timeout, log, minimum, *rest):
            log.write_text(text, encoding='utf-8')
            return turn.parse_plan(0, text, minimum)
        called = self.mock('turn.dry', side_effect=solve)

        def observe(adb, b, animated, attempt, deadline, sample):
            f = second if self.observe.call_count == 1 else self.next_board(second)
            sample(__import__('cv2').cvtColor(f, __import__('cv2').COLOR_BGR2RGB).tobytes()); attempt.confirmed = True
        self.observe.side_effect = observe
        err = StringIO()
        with redirect_stderr(err):
            result = self.cli(*extra)
        return result, err.getvalue(), called

    def test_l_shield_wave_passes_its_flags_and_prints_plan_rule(self):
        result, err, called = self.run_wave({'l-shield': {'groups': 1}}, ['--l-groups=1', '--max-moves=23'], '--max-turns', '1')   # (23: what the loop allows here)
        self.assertEqual(result['sent'], 1, result)   # the move was played; what stops the loop afterwards is the wave book (no next-wave reference in this fake)
        self.assertTrue(result['down_attempted'])
        flags = called.call_args_list[0].args[1]
        self.assertIn('--l-groups=1', flags)
        self.assertNotIn('--combo-policy=auto', flags)
        status = [l for l in err.splitlines() if l.startswith('STATUS ')][0]
        self.assertIn(' plan_rule=l-shield(groups=1/1,first_batch_only,ok)', status)

    def test_a_log_that_does_not_show_the_l_stops_before_the_touch(self):
        second = self.prepare({'l-shield': {'groups': 3}})
        self.frames = [self.frame, self.frame, second]
        self.scan.side_effect = [dict(self.hud, hp=(205643, 205643))] + [dict(self.hud, hp=(197375, 205643))] * 3
        text = self.plan + '[TOS] L_GROUPS_RESULT=3/3 ok\n'
        text = text.replace('[TOS] DRY_RUN=1 (no touch sent)\n', '') + '[TOS] DRY_RUN=1 (no touch sent)\n'
        labels = tuple(turn.NAMES[c] for c in turn.PLAIN)
        def solve(frame, flags, timeout, log, minimum, *rest):
            log.write_text(text, encoding='utf-8'); return [(1, 0), (1, 1)], list(labels)
        self.mock('turn.dry', side_effect=solve)
        result = self.cli('--max-turns', '1')
        self.assertEqual(result['exit'], 2, result)
        self.assertIn('plan_handoff:l-shield:plan_unverified', result['reason'])
        self.assertFalse(result['down_attempted'])


if __name__ == '__main__':
    unittest.main()
