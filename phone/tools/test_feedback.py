"""Offline feedback, admission, frozen evaluation, promotion and rollback tests."""
import csv
import json
from pathlib import Path
import tempfile
from unittest.mock import patch

import cv2
import numpy as np
import feedback as f
import retrain as r
from model_store import active, portrait_rows, rune_path, sha
from ocr import corrected, normalize
import ocr_cache

ocr_cache.install()  # OCR model output replayed from the committed fixture (see ocr_cache.py)


def refuses(fn,part):
    try: fn()
    except ValueError as e: assert part in str(e),e
    else: raise AssertionError(part)


def save_labels(review,rows):
    with (review/'labels.csv').open('w',encoding='utf-8',newline='') as out:
        w=csv.writer(out); w.writerow(f.LABEL_FIELDS); w.writerows(rows)


def collection(root):
    archive=f.ARCHIVE/'celestial-local-20261204-0919/t2'; review=root/'review'; run=root/'captured'; run.mkdir()
    for src,dst in [('ref.png','ref.png'),('post.png','post.png'),('plan.log','plan.log')]: (run/dst).write_bytes((archive/src).read_bytes())
    (run/'labels.txt').write_text(('heart:normal '*6+'\n')*5,encoding='utf-8'); (run/'visual.txt').write_text('Test-only independent annotation')
    (run/'recognizer.log').write_text(''.join(f"[TOS] BOARD_ROW{n}=Water,Water,Water,Water,Water,Water\n" for n in range(5)))
    spec=dict(pre='ref.png',post='post.png',plan='plan.log',board='labels.txt',board_evidence='visual.txt',recognizer='recognizer.log')
    model=dict(base=np.array(['unknown']),variant=np.array(['fog_unknown']),x=np.zeros((1,432)))
    # The fake reader emits a counter only. No device, online OCR, or real labels.
    rows=[('7',.98,682,1992),('Combo!!',.95,872,2045),('+143%',.99,940,1969)]
    assert f.combo(rows)==7 and f.combo(rows+[('6',.9,669,1993)]) is None and f.combo(rows[:1]) is None
    with patch.object(f.screen,'rows',return_value=rows):
        ids=f.examine_turn(run,spec,review,lambda:None,model,'mock',f.DATASETS/'cells'); assert len(ids)==30
        assert ids==f.examine_turn(run,spec,review,lambda:None,model,'mock',f.DATASETS/'cells')
        refuses(lambda:f.examine_turn(run,dict(spec,recognizer='plan.log'),review,lambda:None,model,'mock',f.DATASETS/'cells'),'echo')
    item=json.loads((review/'items'/ids[0]/'item.json').read_bytes()); out=item['outcome']
    assert item['auto']['label']=='heart:normal' and {'board-vs-recognizer','recognizer-vs-shadow','low-or-unknown'}<=set(item['flags'])
    assert (out['counter'],out['first'],out['total'])==(7,5,7) and len(out['post_bases'])==30 and 'combo-disagreement' not in out['flags']
    row=dict(id=ids[0],label='',source='',evidence=''); assert r.admission(review,row)[1]['source']=='verified-board'
    refuses(lambda:r.admission(review,dict(row,label='heart:normal',source='outcome',evidence=str(run/'visual.txt'))),'cannot establish')
    assert r.admission(review,dict(row,label='heart:normal',source='visual',evidence=str(run/'visual.txt')))
    false=f.outcome((run/'plan.log').read_text(encoding='utf-8'),[('9 Combo!',.9,1,1)],['wood']*30)
    assert 'combo-disagreement' in false['flags']; assert f.outcome((run/'plan.log').read_text(encoding='utf-8'),[],['wood']*30)['counter'] is None
    with patch.object(f.screen,'rows',return_value=[('5 Combo!',.9,1,1)]):
        ids2=f.examine_turn(run,dict(spec,phase='first'),review,lambda:None,model,'mock',f.DATASETS/'cells')
    assert r.admission(review,dict(row,id=ids2[0],label='heart:normal',source='outcome',evidence=str(run/'visual.txt')))
    with patch.object(f.screen,'rows',return_value=rows):
        ids3=f.examine_turn(run,{'pre':'ref.png'},review,lambda:None,model,'mock',f.DATASETS/'cells')
    assert r.admission(review,dict(row,id=ids3[0])) is None
    (run/'visual.txt').write_text('Changed after collection')
    refuses(lambda:r.admission(review,row),'evidence for this label changed')
    print('PASS: five board signals/contexts, counter ambiguity, idempotence, evidence checks and admission.')


def portrait_evidence(root):
    import build_portrait_dataset as bp
    import labelled
    from review_queue import item
    data=root/'portraits'; run=root/'live'; run.mkdir(); review=root/'portrait-review'
    source=f.ARCHIVE/'cards-ocr-20261204-0302'; grid=run/'grid.png'; detail=run/'detail.png'
    grid.write_bytes((source/'05-detail-before.png').read_bytes()); original=(source/'05-detail-after.png').read_bytes(); detail.write_bytes(original)
    name='銀曉信徒'; pair=dict(grid=grid,detail=detail,col=0,row=1,slot='6',verified_name=name,source='visual inspection')
    engine=bp.screen.engine(); [record]=bp.build(run.name,[pair],engine,data); assert record['ocr_detail_hash']==f.digest(detail)
    manifest=data/run.name/'manifest.json'
    def store(row): manifest.write_text(json.dumps([row],ensure_ascii=False),encoding='utf-8')
    def collect(): return f.examine_portraits(run,review,lambda:engine,data)
    with patch.object(f,'advisory_gallery',return_value=[]):
        [key]=collect(); info=item(review,key); line=dict(id=key,label='',source='',evidence='')
        assert labelled.trusted_detail(info) and r.admission(review,line)
        legacy=dict(record); del legacy['ocr_detail_hash']
        detail.write_bytes(grid.read_bytes())
        refuses(collect,'differs from the OCR evidence'); refuses(lambda:r.admission(review,line),'evidence changed')
        store(legacy); [stale]=collect(); assert item(review,stale)['auto'] is None
        row=dict(line,id=stale); assert not labelled.persist(review,row,root/'public') and r.admission(review,row) is None
        detail.write_bytes(original); [ok]=collect(); assert labelled.trusted_detail(item(review,ok))
        for exclusion in (dict(test_only=True),dict(gallery=False),dict(detail=str(source/'05-detail-after.png'))):
            store(dict(legacy,**exclusion)); assert collect()==[]
        store(dict(legacy,slot='')); refuses(collect,'verified inventory slot')
        # Items from the old collector had no pin for the OCR bytes or gallery eligibility.
        for k in ('ocr_detail_hash','gallery_eligible'):
            old=dict(info); del old[k]; oldid=f.record(review,cv2.imread(str(review/'items'/key/'crop.png')),old)
            oldrow=dict(line,id=oldid); assert not labelled.persist(review,oldrow,root/'public') and r.admission(review,oldrow) is None
    print('PASS: pinned OCR, fresh legacy OCR, stale queue refusal, same-pass and gallery exclusions, and required slots.')


def versions(root,kind):
    data=root/kind; store=data/'models'; store.mkdir(parents=True); review=root/('queue-'+kind); review.mkdir()
    size=180 if kind=='cells' else 116; rng=np.random.default_rng(22)
    crops=[rng.integers(0,256,(size,size,3),dtype=np.uint8) for _ in range(4)]; vec=[f.features(im) for im in crops]
    names=['water:normal','heart:normal'] if kind=='cells' else ['card A','card B']
    def meta(i,label,**kw): return dict(run='train'+str(i),frame='frame'+str(i),crop_hash=sha(crops[i].tobytes()),slot=str(i),label=label,**kw)
    train=[meta(i,names[i]) for i in range(2)]; held=[dict(train[i],run='reserved',slot='h'+str(i),frame='h'+str(i),crop_hash='held'+str(i)) for i in range(2)]
    x=np.stack(vec[:2]); y=x.copy(); (store/'holdout.json').write_bytes(r.blob(held)); np.save(store/'holdout.npy',y)
    pin=root/(kind+'-pin'); pin.write_bytes(r.blob({kind:r.split_pin(held,y)}))
    with patch.object(r,'PIN',pin):
        m=r.score(kind,train,x,held,y); assert m['overall']==[2,2]; r.publish(store,kind,train,x,m,None)
        evidence=root/'proof.txt'; evidence.write_text('Test-only fixture'); source=dict(grid=str(evidence),detail=str(evidence)); dh=f.digest(evidence)
        def queue(im,label,n,**kw):
            info=dict(kind=kind,run='new',frame=dh if kind=='portraits' else 'f',detail_hash=dh,slot=str(n),files=source,auto=None); info.update(kw)
            key=f.record(review,im,info); return [key,label,'visual',str(evidence)]
        new=queue(crops[2],names[0],20); leaked=queue(crops[3],names[1],21,**({'run':'reserved'} if kind=='cells' else {'slot':'h0'}))
        save_labels(review,[new,leaked]); assert r.fit(kind,data,review); v2=active(data); assert v2.name=='v2' and len(json.loads((v2/'rows.json').read_bytes()))==3
        assert (rune_path(data)==v2/'model.npz') if kind=='cells' else len(portrait_rows(data))==3
        assert not r.fit(kind,data,review); r.set_active(store,'v1'); assert active(data).name=='v1'
        # Candidate improves the total or ties but loses a supported class. Do not publish.
        drop={k:list(v) for k,v in m.items()}; drop['class/'+names[1]][0]=0
        with patch.object(r,'score',side_effect=[m,drop]): assert not r.fit(kind,data,review)
        assert active(data).name=='v1' and not (store/'v3').exists()
        r.set_active(store,'v2'); correction=[new[0],names[1],*new[2:]]; save_labels(review,[correction])
        with patch.object(r,'score',side_effect=[m,drop]): assert not r.fit(kind,data,review)
        assert active(data).name=='v2' and r.fit(kind,data,review)
        revised=json.loads((active(data)/'rows.json').read_bytes()); assert len(revised)==3 and revised[-1]['label']==names[1]
        assert json.loads((v2/'rows.json').read_bytes())[-1]['label']==names[0]
        independent=queue(crops[2],names[0],99,run='other'); save_labels(review,[independent])
        refuses(lambda:r.fit(kind,data,review),'independent samples'); assert active(data).name=='v3'
        (store/'holdout.json').write_bytes(r.blob(held[:1])); refuses(lambda:r.fit(kind,data,review),'fixed holdout changed')
    print('PASS:',kind,'immutable versions, deduplication, holdout isolation, per-class veto, rollback and tamper refusal.')


if __name__=='__main__':
    assert corrected('隧伍資訊 已遥定 潜力')=='隊伍資訊 已選定 潛力' and corrected('隧道')=='隧道' and normalize('隧伍')==normalize('隊伍')
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp); collection(root); portrait_evidence(root)
        for k in r.KINDS: versions(root,k)
