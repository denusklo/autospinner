"""Offline recognition tests. The recorded PNGs contain small battle regions only."""
import copy
import json
from pathlib import Path
import shutil
import tempfile
import unittest

import numpy as np
import stage_plan
import turn
import wave_id as wid
import ocr_cache

ocr_cache.install()  # OCR model output replayed from the committed fixture (see ocr_cache.py)


def evidence(stage,n):
    plan=stage_plan.PLANS/(stage+'.json'); s=stage_plan.load(plan); lib=wid.Library(plan,s)
    folder=wid.library_path(plan,s)/f'w{n}'; m=lib.rows[n]
    frame=np.full((1170,540,3),45,np.uint8)
    frame[wid.ART]=turn.screen.read_frame(folder/'enemy.png')
    if 'badge' in m: wid.badge(frame,m['x'])[:]=turn.screen.read_frame(folder/'badge.png')
    return s,lib,frame


def complete_fixture_preview(stage):
    # Synthetic test data only. Do not invent missing waves in the shipped plans.
    for w in stage['waves']:
        if not w['enemies']: w['enemies']=[f"Fixture enemy {w['wave']}"]
        if not w['skills']:
            w['skills']=[dict(id=1926,rule='Test fixture: no first-batch Wood.')]; w['solver']['first-wave-no']='g'


class WaveTests(unittest.TestCase):
    def test_shipped_enemy_and_skill_evidence(self):
        for stage,n in [('penance',1),('penance',2),('momoyama',4),('pursuit',4)]:
            with self.subTest(stage=stage,n=n):
                s,lib,f=evidence(stage,n); expected=n if stage=='penance' else None
                self.assertEqual(lib.identify(f,{}),(expected,dict(enemy_art=n,skill_badge=n)))
                x=lib.rows[n]['x']; f[250,x]^=1
                self.assertEqual(lib.identify(f,{}),(None,dict(enemy_art=n)))
                name=s['waves'][n-1]['enemies'][0]
                d=wid.observations([(name,.99,500,340)]); self.assertEqual(lib.identify(f,d),(expected,dict(enemy_art=n,enemy_name=n)))
                for row in [(name,.7,500,340),(name,.99,500,1600),(name[:3],1,500,340)]:
                    self.assertIsNone(lib.identify(f,wid.observations([row]))[0])
        _,lib,f=evidence('momoyama',7); self.assertIsNone(lib.identify(f,{})[0])

    def test_blank_or_repeated_badge_is_not_a_second_signal(self):
        s,_,a=evidence('penance',1); _,_,b=evidence('penance',2)
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'copy.json'
            with self.assertRaisesRegex(ValueError,'Insufficient visible detail'):
                wid.record(p,s,1,a,skill='1926',x=412)  # Blank background.
            wid.record(p,s,1,a,skill='1926',x=82)
            wid.badge(b,300)[:]=wid.badge(a,82); wid.record(p,s,2,b,skill='3248',x=300)
            self.assertEqual(wid.Library(p,s).identify(a,{}),(None,{'refusal':'ambiguous_skill'}))

    def test_counter_exactness_and_disagreement(self):
        s,lib,f=evidence('pursuit',4); blank=np.zeros_like(f)
        def rows(*tokens): return dict(wid.observations(tokens),transition=True)
        def line(t,s=.99,x=570,y=590): return (t,s,x,y)
        self.assertEqual(lib.identify(blank,rows(line('Battle 04/08'))),(4,dict(counter=4)))
        for tokens in [(line('Battle 4'),),(line('Battle 4/8'),),(line('Battle 07/06'),),
                       (line('Battle 04/06'),),(line('Battle 00/08'),),(line('Battle 04/08',.80),),
                       (line('Battle 04/08',y=1330),),(line('Battle 04/08'),line('Battle 03/08'))]:
            self.assertIsNone(lib.identify(f,rows(*tokens))[0],tokens)
        self.assertIsNone(lib.identify(f,rows(line('Battle 03/08')))[0])
        wrong=s['waves'][7]['enemies'][0]; self.assertIsNone(lib.identify(f,wid.observations([(wrong,1,500,300)]))[0])
        self.assertIsNone(lib.identify(f,{},previous_counter=3)[0])

    def test_counter_rejects_a_second_fraction_without_battle(self):
        _,lib,f=evidence('pursuit',4); f[:]=45
        exact=('Battle 04/08',.996,570,559)
        for fraction in [('05/08',.999,570,620),('04/08',.6,920,580)]:
            data=wid.observations([exact,fraction]); self.assertEqual(lib.identify(f,data),(None,{'refusal':'unreadable_wave_counter'}))

    def test_incomplete_preview_is_not_proof_of_uniqueness(self):
        s,_,f=evidence('momoyama',4); plan=stage_plan.PLANS/'momoyama.json'
        for missing in ('enemies','skills'):
            complete=copy.deepcopy(s); complete_fixture_preview(complete)
            self.assertEqual(wid.Library(plan,complete).identify(f,{})[0],4)
            complete['waves'][1][missing]=[]; lib=wid.Library(plan,complete)
            self.assertIsNone(lib.identify(f,{})[0]); self.assertEqual(lib.identify(f,{'wave_counters':[(4,8)]})[0],4)

    def test_full_header_rejects_extra_missing_duplicate_and_uncertain_names(self):
        s,lib,f=evidence('penance',1); name=s['waves'][0]['enemies'][0]; pair=s['waves'][3]['enemies']
        def obs(*rows): return wid.observations([(text,score,160+270*i,340) for i,(text,score) in enumerate(rows)])
        for data in (obs((name,1),('Unlisted enemy',1)),obs((name,1),(name,1)),obs((name,1),('Blur',.5)),obs((pair[0],1))):
            self.assertEqual(lib.identify(f,data),(None,{'refusal':'unresolved_enemy_header'}))
        self.assertEqual(lib.identify(np.zeros_like(f),obs(*[(k,1) for k in reversed(pair)])),(None,dict(enemy_name=4)))
        alternate=name.replace('‧','·'); s['waves'][4]['enemies']=[alternate]
        self.assertEqual(lib.identify(f,obs((name,1))),(None,{'refusal':'ambiguous_enemy_name'}))

    def test_real_ocr_name_contradicts_art_and_badge(self):
        s,lib,f=evidence('penance',1); f[148:184,170:370]=turn.screen.read_frame(turn.HERE/'fixtures/penance-name-ocr.png')
        data=turn.scan(f,turn.screen.engine()); expected=wid.compact(s['waves'][1]['enemies'][0])
        self.assertEqual(data['wave_names'],[expected]); self.assertEqual(expected,wid.compact('夺霸凶猴·猿真'))
        self.assertEqual(lib.identify(f,data),(None,dict(enemy_art=1,enemy_name=2,skill_badge=1,refusal='conflicting_wave_evidence')))

    def test_real_banner_ocr(self):
        s,lib,f=evidence('pursuit',4); f[:]=45
        f[wid.BANNER]=turn.screen.read_frame(stage_plan.PLANS/'pursuit/refs/w4/counter.png')
        data=turn.scan(f,turn.screen.engine()); self.assertTrue(data['transition']); self.assertEqual(lib.identify(f,data),(4,dict(counter=4)))

    def test_verified_hp_pair_bound_to_both_scenes(self):
        s,_,old=evidence('momoyama',3); _,_,new=evidence('momoyama',4); hp=(205643,205643)
        for n,f in ((3,old),(4,new)):
            f[596:620]=turn.screen.read_frame(stage_plan.PLANS/f'momoyama/refs/w{n}/hp.png')
        with tempfile.TemporaryDirectory() as tmp:
            plan=Path(tmp)/'copy.json'
            for n,f in ((3,old),(4,new)): wid.record(plan,s,n,f,hp='205643/205643')
            lib=wid.Library(plan,s)
            self.assertTrue(lib.entry_hp(3,old,old[596:620],hp,new,hp))
            self.assertFalse(lib.entry_hp(3,old,old[596:620],hp,new,(205642,205643)))
            for y in (40,600):
                wrong=new.copy(); wrong[y,5]^=1; self.assertFalse(lib.entry_hp(3,old,old[596:620],hp,wrong,hp))
            self.assertFalse(lib.entry_hp(3,new,new[596:620],hp,old,hp))

    def test_recorder_roundtrip_and_refusals(self):
        s,_,f=evidence('momoyama',4); complete_fixture_preview(s)
        with tempfile.TemporaryDirectory() as tmp:
            plan=Path(tmp)/'copy.json'; plan.write_text(json.dumps(s)); root=wid.library_path(plan,s)
            with self.assertRaises(ValueError): wid.record(plan,s,4,f,skill='703',x=144)
            self.assertFalse(root.exists()); out=wid.record(plan,s,4,f,skill='first-water-fire-wood',x=144)
            self.assertEqual({p.name for p in out.iterdir()},{'enemy.png','badge.png','reference.json'})
            self.assertEqual(wid.Library(plan,s).identify(f,{})[0],4)
            with self.assertRaises(ValueError): wid.record(plan,s,4,f)
            changed=copy.deepcopy(s); changed['waves'][3]['enemies']=['Different enemy']
            self.assertIsNone(wid.Library(plan,changed).identify(f,{})[0])
            repeated=copy.deepcopy(s); repeated['waves'][1]['enemies']=s['waves'][3]['enemies'][:]
            self.assertIsNone(wid.Library(plan,repeated).identify(f,{})[0])
            wid.record(plan,s,3,f); self.assertIsNone(wid.Library(plan,s).identify(f,{})[0])  # Same artwork on two references.
            shutil.copyfile(out/'enemy.png',out/'badge.png')
            with self.assertRaisesRegex(ValueError,'Changed wave crop'): wid.Library(plan,s)


if __name__=='__main__': unittest.main()
