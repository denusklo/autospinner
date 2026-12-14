"""Exercise the portable label boundary without raw archives, model stores, or a device."""
import tempfile
import warnings
import json
from unittest.mock import patch
from pathlib import Path

import cv2
import numpy as np

import labelled as lab
import retrain
from feedback import record
from review_queue import change, human_label, register, sheet
from rune_data import cells, digest


def refuses(action):
    try: action()
    except ValueError: return
    raise AssertionError('Expected refusal.')


def exercise(data):
    review=data/'review'; run=data/'sample'; run.mkdir(); public=data/'labelled'
    frame=run/'pre.png'; screen=np.zeros((2340,1080,3),np.uint8)
    screen[:400]=255  # Pixels outside the game board must not enter the crop.
    crop=list(cells(screen))[0]; crop[:]=[30,20,10]; assert cv2.imwrite(str(frame),screen)
    proof=run/'visual.txt'; proof.write_text('Synthetic cell annotation.')
    files={'pre':str(frame),'board_evidence':str(proof)}
    meta=dict(kind='cells',col=0,row=0,run=run.name,frame=digest(frame),files=files,
              file_hashes={k:digest(Path(v)) for k,v in files.items()},flags=['test'],auto=None,
              agent_board=['w^','water','shocked'],outcome={'phase':'first','first':3,'counter':3})
    key=record(review,crop,meta); register(review,[key]); blank=sheet(review)[key]
    assert not lab.persist(review,blank,public) and not public.exists()
    row=dict(blank,source='outcome',label='water:shocked',evidence=str(proof))
    assert lab.persist(review,row,public) and not lab.persist(review,row,public)
    assert not lab.persist(review,dict(row,source='visual'),public)
    bad=record(review,crop,dict(meta,outcome={'phase':'first','first':3,'counter':None}))
    refuses(lambda:lab.persist(review,dict(row,id=bad),public))
    human=human_label(review,key,dict(base='water',state='shocked',handling='do not touch',remarks='PRIVATE TEST NOTE'))
    for private in (dict(human,source='user-chat'),dict(human,source='page-answer',label='',answer='A private decision.')):
        assert not lab.persist(review,private,data/'private') and not (data/'private').exists()
        assert retrain.admission(review,private) is None
    refuses(lambda:lab.persist(review,dict(human,evidence=str(proof)),public))
    assert lab.persist(review,human,public)
    [saved]=lab.catalogue(public).values(); assert saved['source']==lab.RUNE_PAGE and not lab.persist(review,row,public)
    def import_saved(answer, dest):
        # Present one saved page revision at a time. The importer must read the same revision.
        change(review,lambda rows:rows.update({key:answer}))
        return lab.persist(review,answer,dest)
    # Re-import in nonchronological order. A repeated confirmation must supersede the middle correction.
    history=data/'history'; first=dict(human,time='2026-12-01T00:00:00+00:00')
    last=dict(first,time='2026-12-03T00:00:00+00:00'); middle=dict(human,time='2026-12-02T00:00:00+00:00',
        base='heart',label='heart:normal',state='normal',handling='clear only if useful')
    assert import_saved(first,history) and import_saved(last,history)
    assert not import_saved(middle,history) and not import_saved(last,history)
    refuses(lambda:import_saved(dict(middle,time=last['time']),history))
    [latest]=lab.catalogue(history).values(); assert (latest['time'],latest['type'])==(last['time'],'water')
    # Each state has its own name limit. A compound label must not become a single model label.
    name='x'*80; combo=human_label(review,key,dict(base='unknown',state=['new','shocked','fogged'],new_state=name,handling='must clear'))   # work order 86: a new name with the handling unknown is held, so this boundary test uses a known handling
    assert (combo['state'],combo['label'])==('fogged;shocked;'+name,'unknown:fog_unknown;shocked;'+name)
    multi=data/'multi'
    assert lab.persist(review,combo,multi) and not lab.persist(review,combo,multi)
    [copy]=lab.catalogue(multi).values(); assert copy['state']==combo['state']
    [(_,trained,_)]=lab.training(multi,'cells'); assert trained['label']==combo['label']  # a multi-state answer is one class of its own
    refuses(lambda:lab.persist(review,dict(combo,label='unknown:shocked'),multi))
    for bad_state in ('fogged;;shocked','fogged;=private','fogged;shocked;shocked','x'*81):
        refuses(lambda:lab.validate(dict(copy,state=bad_state)))
    # Before these choices existed, a user could save one as a custom name. Its CSV stays valid.
    ext=data/'expanded'; migrated=dict(human,state='shield;briar',label='water:shield;briar')
    assert import_saved(migrated,ext)
    reordered=dict(migrated,state='briar;shield',label='water:briar;shield')
    assert not import_saved(reordered,ext)  # The same time and states are not a conflict.
    [prior]=lab.catalogue(ext).values(); assert prior['state']=='shield;briar'
    for choice in ('briar','thorn','shield','curse','iced','hurricane','burning','hidden','monochrome','elf_mark',
                   'disaster_mark','no_solvable','edge_no_clear','puzzle_outline','go','end','disguised'):
        entry=human_label(review,key,dict(base='water',state=choice,handling='unknown'))
        assert lab.persist(review,entry,ext)
        [fresh]=lab.catalogue(ext).values(); assert fresh['state']==choice and fresh['time']==entry['time']
        [(_,trained,_)]=lab.training(ext,'cells'); assert trained['label']==('unknown:hidden' if choice=='hidden' else 'water:'+choice),choice  # fit trains it for a user answer only
    # Restore the synthetic single-state queue answer for the model-correction checks below.
    human=human_label(review,key,dict(base='water',state='shocked',handling='do not touch'))
    assert len(list((public/'crops').iterdir()))==1
    assert 'PRIVATE TEST NOTE' not in (public/'labels.csv').read_text(encoding='utf-8')
    # A copied dataset and no review queue still supply the original pixels and holdout group.
    isolated=data/'absent-review'; [(_,candidate,_)]=retrain.candidates('cells',data/'cells',isolated)
    assert candidate['label']=='water:shocked' and candidate['source']==lab.RUNE_PAGE
    assert retrain.overlaps(candidate,[{'run':run.name}],'cells')
    assert not retrain.overlaps(candidate,[{'run':'other'}],'cells')
    # Promote a real portable row, then correct the same cell through the offline queue.
    store=data/'cells/models'; store.mkdir(parents=True); base=[]; held=[]; x=np.eye(2,432)
    for n,label in enumerate(('water:shocked','heart:normal')):
        base.append(dict(run='base',frame='train'+str(n),crop_hash='base'+str(n),label=label))
        held.append(dict(run='hold',frame='held'+str(n),crop_hash='held'+str(n),label=label))
    pin=data/'pin.json'; pin.write_bytes(retrain.blob({'cells':retrain.split_pin(held,x)}))
    (store/'holdout.json').write_bytes(retrain.blob(held)); np.save(store/'holdout.npy',x)
    retrain.publish(store,'cells',base,x,retrain.score('cells',base,x,held,x),None)
    with patch.object(retrain,'PIN',pin):
        assert retrain.fit('cells',store.parent,review)
        human=human_label(review,key,dict(base='heart',state='normal',handling='unknown'))
        assert retrain.fit('cells',store.parent,review) and not retrain.fit('cells',store.parent,review)
        for ver,label in [('v2','water:shocked'),('v3','heart:normal')]:
            rows=json.loads((store/ver/'rows.json').read_bytes()); assert len(rows)==3
            assert (rows[-1]['sample'],rows[-1]['label'])==(saved['sample'],label)
        assert lab.catalogue(public)[saved['sample']]['type']=='heart'
    p=public/saved['crop']; assert np.array_equal(cv2.imread(str(p)),crop)
    raw=p.read_bytes(); p.write_bytes(raw+b'bad'); refuses(lambda:list(lab.training(public,'cells')))
    p.write_bytes(raw); full=review/'items'/key/'crop.png'; full.write_bytes(frame.read_bytes())
    refuses(lambda:lab.persist(review,human,public))
    size=data/'size'; size.mkdir()
    with (size/'fixture').open('wb') as out:
        out.truncate(lab.LIMIT)
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always'); assert lab.size_check(size)==50_000_000 and not caught
            out.truncate(lab.LIMIT+1); assert lab.size_check(size)==50_000_001
            assert len(caught)==1 and '50 MB' in str(caught[0].message)
    print('PASS: provenance, source pixels, user correction, deduplication, held runs, tamper refusal, and 50 MB boundary.')


def portrait_withdrawal(data):
    import ask_user
    review=data/'review'; public=data/'labelled'; run=data/'capture'; run.mkdir()
    grid=np.zeros((2340,1080,3),np.uint8); assert cv2.imwrite(str(run/'grid.png'),grid)
    _,[key]=ask_user.ask(run,['0,0'],card=True,slot=1,review=review)
    def names(queue): return [r['label'] for _,r,_ in retrain.candidates('portraits',data/'portraits',queue)]
    def save(name): return human_label(review,key,dict(name=name))
    first=save('First reading'); assert names(review)==['First reading']
    corrected=save('Corrected name'); assert names(review)==['Corrected name']
    # Seed a private model that already contains the corrected observation.
    kind='portraits'; store=data/kind/'models'; store.mkdir(parents=True)
    [(_,imported,vec)]=retrain.candidates(kind,data/kind,review)
    train=[dict(frame='base'+str(n),slot=str(n+10),crop_hash='baseline'+str(n),label=name)
           for n,name in enumerate(('Corrected name','Confirmed later'))]
    held=[dict(r,frame='hold'+str(n),slot='h'+str(n),crop_hash='held'+str(n)) for n,r in enumerate(train)]
    # Use distinct reference vectors. The black test crop occupies histogram bin zero.
    y=np.eye(3,len(vec))[1:]; x=np.vstack([y,vec]); (store/'holdout.json').write_bytes(retrain.blob(held)); np.save(store/'holdout.npy',y)
    pin=data/'pin.json'; pin.write_bytes(retrain.blob({kind:retrain.split_pin(held,y)}))
    rows=train+[imported]; retrain.publish(store,kind,rows,x,retrain.score(kind,rows,x,held,y),None)
    withdrawal=save('unknown'); assert names(review)==[] and not list(lab.training(public,'portraits'))
    assert names(data/'absent')==[]  # A portable copy needs no private review sheet to honor a withdrawal.
    [marker]=lab.catalogue(public,include_withdrawn=True).values()
    assert marker['source']=='user-withdrawn' and marker['time']==withdrawal['time'] and not marker['card_name']
    before=(public/'labels.csv').read_bytes(); assert not lab.persist(review,withdrawal,public)
    assert not lab.persist(review,corrected,public) and not lab.persist(review,first,public)
    refuses(lambda:lab.persist(review,dict(corrected,time=withdrawal['time']),public))
    assert (public/'labels.csv').read_bytes()==before and names(review)==[]
    with patch.object(retrain,'PIN',pin):
        assert retrain.fit(kind,data/kind,review) and not retrain.fit(kind,data/kind,review)
        assert json.loads((store/'v2/rows.json').read_bytes())==train
        assert json.loads((store/'v1/rows.json').read_bytes())==rows
    later=save('Confirmed later'); assert names(review)==['Confirmed later'] and names(data/'absent')==['Confirmed later']
    assert not lab.persist(review,withdrawal,public) and not lab.persist(review,later,public)
    with patch.object(retrain,'PIN',pin):
        assert retrain.fit(kind,data/kind,review)
        assert json.loads((store/'v3/rows.json').read_bytes())[-1]['label']=='Confirmed later'
    print('PASS: corrected portrait, durable withdrawal, repeat import, stale refusal, later confirmation.')


def portrait_unsupported_reconfirmation(data,*,expect_promotion):
    import ask_user
    from build_portrait_dataset import center
    kind='portraits'; portraits=data/kind; store=portraits/'models'; review=data/'review'; public=data/'labelled'
    store.mkdir(parents=True); run=data/'capture'; run.mkdir()
    grid=np.zeros((2340,1080,3),np.uint8); x,y=center(1,0); grid[y-60:y+60,x-60:x+60]=255
    assert cv2.imwrite(str(run/'grid.png'),grid)
    keys=[ask_user.ask(run,[f'{col},0'],card=True,slot=col+1,review=review)[1][0] for col in (0,1)]
    human_label(review,keys[0],dict(name='Old name'))
    [(_,old,vec)]=retrain.candidates(kind,portraits,review)
    # The second fixture needs the old slot 1 observation for a correct benchmark prediction.
    base=[dict(frame=f'base{n}',slot=str(n+10),crop_hash=f'base{n}',label=name)
          for n,name in enumerate(('Old name','Supported name'))]
    held=[dict(r,frame=f'held{n}',slot=f'h{n}',crop_hash=f'held{n}') for n,r in enumerate(base)]
    y=np.eye(3,len(vec))[1:]; train=base+[old]; vectors=np.vstack([y,vec])
    if not expect_promotion: y[0]=vec
    pin=data/'pin.json'; pin.write_bytes(retrain.blob({kind:retrain.split_pin(held,y)}))
    (store/'holdout.json').write_bytes(retrain.blob(held)); np.save(store/'holdout.npy',y)
    metrics=retrain.score(kind,train,vectors,held,y); assert metrics['overall']==[2,2]
    retrain.publish(store,kind,train,vectors,metrics,None)
    parent={p.name:p.read_bytes() for p in (store/'v1').iterdir()}

    withdrawal=human_label(review,keys[0],dict(name='unknown')); assert lab.persist(review,withdrawal,public)
    assert lab.catalogue(public,include_withdrawn=True)[old['sample']]['source']==lab.WITHDRAWN
    human_label(review,keys[0],dict(name='Unsupported name'))
    human_label(review,keys[1],dict(name='Supported name'))
    with patch.object(retrain,'PIN',pin):
        assert retrain.fit(kind,portraits,review)==expect_promotion
        latest=lab.catalogue(public); assert latest[old['sample']]['card_name']=='Unsupported name'
        assert {p.name:p.read_bytes() for p in (store/'v1').iterdir()}==parent
        if not expect_promotion:
            assert retrain.active(portraits).name=='v1' and not (store/'v2').exists()
            decision=json.loads((store/'decisions.jsonl').read_bytes()); assert not decision['promote']
            assert decision['metrics']['class/Old name']==[0,1] and decision['metrics']['overall']==[1,2]
            print('PASS: a class regression blocks promotion after an unsupported reconfirmation.')
            return
        assert retrain.active(portraits).name=='v2'
        rows=json.loads((store/'v2/rows.json').read_bytes())
        assert all(r.get('sample')!=old['sample'] for r in rows), 'Inherited the obsolete slot 1 name.'
        assert rows[:2]==base and len(rows)==3 and rows[2]['slot']=='2' and rows[2]['label']=='Supported name'
        assert rows[2]['source']=='user-verified' and all(r['label']!='Unsupported name' for r in rows)
        assert json.loads((store/'v2/scores.json').read_bytes())['metrics']==metrics
        assert not retrain.fit(kind,portraits,data/'absent-review') and not (store/'v3').exists()
    print('PASS: an unsupported reconfirmation removes only the obsolete observation before promotion.')


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp: exercise(Path(tmp))
    with tempfile.TemporaryDirectory() as tmp: portrait_withdrawal(Path(tmp))
    for promote in (True,False):
        with tempfile.TemporaryDirectory() as tmp: portrait_unsupported_reconfirmation(Path(tmp),expect_promotion=promote)
