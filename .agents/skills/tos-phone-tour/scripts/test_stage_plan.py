"""Offline validation and evidence checks for the shipped stage plans."""
import json
from pathlib import Path
import tempfile
import unittest

import stage_plan as sp


class PlanTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'edited.json'
        self.data=sp.load(sp.PLANS/'momoyama.json')

    def invalid(self):
        self.path.write_text(json.dumps(self.data),encoding='utf-8')
        with self.assertRaises(ValueError): sp.load(self.path)

    def test_shipped_plans_and_schema(self):
        schema=json.loads((sp.PLANS/'schema/stage-plan.json').read_bytes()); schema.pop('$schema')
        self.assertEqual(schema,sp.SCHEMA)
        plans={p.stem:sp.load(p) for p in sp.PLANS.glob('*.json')}
        self.assertEqual({k:(p['id'],len(p['waves'])) for k,p in plans.items()},
                         {k:(k,n) for k,n in [('penance',6),('pursuit',8),('momoyama',8),('arena',5),('relic-dark',6)]})
        self.assertEqual(plans['penance']['cost'],dict(stamina=50,tickets=0,coins=250000))
        self.assertEqual(self.data['waves'][3]['solver']['first-wave-have'],'w,f,g')
        self.assertEqual(self.data['waves'][6]['skills'][0]['id'],204)
        self.assertEqual(plans['pursuit']['waves'][6]['mode'],'puzzle-dry')
        self.assertTrue(all(w['mode']=='agent' for w in plans['arena']['waves']))
        relic=plans['relic-dark']   # work order 67: team 1-27, 淪喪於光芒 地獄級; the leader adds 2 s to the 5 s move time
        self.assertEqual((relic['kind'],relic['cost'],relic['move_time_ms']),('pve',dict(stamina=50,tickets=0,coins=250000),7000))
        self.assertEqual([w['solver'].get('first-combos') for w in relic['waves']],['5+',None,'5+','5+','5+','5'])
        self.assertTrue(all(w['mode']=='agent' for w in relic['waves']))
        self.assertEqual([[s['id'] for s in w['skills']] for w in relic['waves']],[[2467],[3451],[1583],[3372,3674],[3690],[3719,3720]])
        self.assertTrue(all(w['note'].split()[0].rstrip('.,') in ('LIKELY','UNLIKELY','UNCERTAIN') or 'Bar 1' in w['note'] for w in relic['waves']))
        # review 67 round 1: W1 is not 'likely'; --avoid-clear (a soft penalty per colour) and --first-wave-have-enhanced (aborts with
        # --rearrange / --convert) are not in the solver blocks; the two-bar waves say that bar 2 ignores the solver block
        self.assertTrue(relic['waves'][0]['note'].startswith('UNCERTAIN'))
        self.assertNotIn('avoid-clear',relic['waves'][0]['solver'])
        self.assertNotIn('first-wave-have-enhanced',relic['waves'][1]['solver'])
        self.assertTrue(all('Bar 2: ignore solver.' in relic['waves'][i]['note'] for i in (3,5)))

    def test_solver_unsupported_flags_and_shapes(self):
        for opts in [{'dry':True},{'no-final':''},{'command':'node'}, {'start':'0,0'}, {'puzzle':'auto'},
                     {'first-combos':'0'}, {'first-combos':'3+ --dry'}, {'first-combos':3},
                     {'first-wave-no':'fire,g'}, {'max-path':'100'}, {'beam':'01\n'}]:
            with self.subTest(opts=opts):
                self.data['waves'][0]['solver']=opts; self.invalid()

    def test_inherited_target_conflicts(self):
        self.data['waves'][0]['solver']={'first-runes':'15'}; self.invalid()
        self.data['defaults']={'first-attr-combos':'3'}; self.invalid()

    def test_wave_order_and_cost_types(self):
        self.data['waves'][0]['wave']=2; self.invalid()
        self.data['waves'][0]['wave']=True; self.invalid()
        self.data['waves'][0]['wave']=1; self.data['cost']['tickets']=False; self.invalid()
        self.data['cost']['tickets']=-1; self.invalid()

    def test_closed_fields_and_limits(self):
        w=self.data['waves'][0]; w['min_hp_percent']=0; self.invalid()
        w['min_hp_percent']=50; w['on_stop']='skip'; self.invalid(); del w['on_stop']
        del self.data['helper']; self.invalid()

    def test_special_handling_never_enables_ordinary_drag(self):
        w=self.data['waves'][0]; w['untouchable']=['weathered']; self.invalid()
        w['untouchable']=[]; w['skills_to_use']=['Pandora']; self.invalid()
        w['skills_to_use']=[]; self.data['kind']='arena'; self.invalid()  # W7 has a PvE freeze handoff.

    def test_known_special_skill_ids_refuse_ordinary_even_without_special_lists(self):
        w=self.data['waves'][0]
        for skill in (703,204,285,185,3024):
            with self.subTest(skill=skill):
                w['skills']=[{'id':skill,'rule':'Test skill.'}]; self.invalid()

    def test_1926_requires_wood_in_effective_exclusion(self):
        self.data=sp.load(sp.PLANS/'penance.json'); solver=self.data['waves'][0]['solver']
        del solver['first-wave-no']; self.invalid()
        for allowed in ('g','d,g','heart,wood'):
            self.data['defaults']['first-wave-no']=allowed
            self.path.write_text(json.dumps(self.data)); sp.load(self.path)
        solver['first-wave-no']='h'; self.invalid()  # The wave overrides the default, not the reverse.

    def test_enhanced_and_plain_three_color_require_different_evidence(self):
        self.data=sp.load(sp.PLANS/'pursuit.json'); w=self.data['waves'][7]; w['mode']='ordinary'; self.invalid()
        w['skills'][0]['id']=1926; w['solver']['first-wave-no']='wood'; self.invalid()  # Independent of wiki ID.
        self.data=sp.load(sp.PLANS/'momoyama.json'); w=self.data['waves'][3]
        w['solver']['first-wave-have']='water,fire'; self.invalid()
        w['solver']['first-wave-have']='water,fire,wood'; self.path.write_text(json.dumps(self.data)); sp.load(self.path)
        w['skills'][0].pop('requirement'); self.invalid()  # Unclassified null-ID skill cannot authorize a turn.

    def test_total_combo_condition_is_not_a_first_batch_option(self):
        self.data=sp.load(sp.PLANS/'penance.json'); w=self.data['waves'][1]
        self.assertNotIn('first-combos',w['solver']); self.assertEqual(w.pop('min_total_combos'),6)
        self.invalid(); w['solver']['first-combos']='6+'; self.invalid()
        for value in (5,True,'6',100):
            w['min_total_combos']=value; self.invalid()

    def test_duplicate_field_rejected_even_if_last_value_is_valid(self):
        raw=json.dumps(self.data).replace('"version": 1','"version": 2, "version": 1')
        self.path.write_text(raw,encoding='utf-8')
        with self.assertRaisesRegex(ValueError,'Duplicate JSON key'): sp.load(self.path)


if __name__=='__main__': unittest.main()
