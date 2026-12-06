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
from review_queue import human_label, register, sheet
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
    refuses(lambda:lab.persist(review,dict(human,evidence=str(proof)),public))
    assert lab.persist(review,human,public)
    [saved]=lab.catalogue(public).values(); assert saved['source']=='user-verified' and not lab.persist(review,row,public)
    # Re-import in nonchronological order. A repeated confirmation must supersede the middle correction.
    history=data/'history'; first=dict(human,time='2026-12-01T00:00:00+00:00')
    last=dict(first,time='2026-12-03T00:00:00+00:00'); middle=dict(human,time='2026-12-02T00:00:00+00:00',
        base='heart',label='heart:normal',state='normal',handling='clear only if useful')
    assert lab.persist(review,first,history) and lab.persist(review,last,history)
    assert not lab.persist(review,middle,history) and not lab.persist(review,last,history)
    refuses(lambda:lab.persist(review,dict(middle,time=last['time']),history))
    [latest]=lab.catalogue(history).values(); assert (latest['time'],latest['type'])==(last['time'],'water')
    # Each state has its own name limit. A compound label must not become a single model label.
    name='x'*80; combo=human_label(review,key,dict(base='unknown',state=['new','shocked','fogged'],new_state=name,handling='unknown'))
    assert (combo['state'],combo['label'])==('fogged;shocked;'+name,'unknown:fog_unknown;shocked;'+name)
    multi=data/'multi'
    assert lab.persist(review,combo,multi) and not lab.persist(review,combo,multi)
    [copy]=lab.catalogue(multi).values(); assert copy['state']==combo['state'] and not list(lab.training(multi,'cells'))
    refuses(lambda:lab.persist(review,dict(combo,label='unknown:shocked'),multi))
    for bad_state in ('fogged;;shocked','fogged;=private','fogged;shocked;shocked','x'*81):
        refuses(lambda:lab.validate(dict(copy,state=bad_state)))
    # Before these choices existed, a user could save one as a custom name. Its CSV stays valid.
    ext=data/'expanded'; migrated=dict(human,state='shield;briar',label='water:shield;briar')
    assert lab.persist(review,migrated,ext)
    reordered=dict(migrated,state='briar;shield',label='water:briar;shield')
    assert not lab.persist(review,reordered,ext)  # The same time and states are not a conflict.
    [prior]=lab.catalogue(ext).values(); assert prior['state']=='shield;briar'
    for choice in ('briar','thorn','shield','curse','iced','hurricane','burning','hidden','elf_mark',
                   'disaster_mark','no_solvable','edge_no_clear','puzzle_outline','go','end','disguised'):
        entry=human_label(review,key,dict(base='water',state=choice,handling='unknown'))
        assert lab.persist(review,entry,ext)
        [fresh]=lab.catalogue(ext).values(); assert fresh['state']==choice and fresh['time']==entry['time']
        assert not list(lab.training(ext,'cells')),choice
    # Restore the synthetic single-state queue answer for the model-correction checks below.
    human=human_label(review,key,dict(base='water',state='shocked',handling='do not touch'))
    assert len(list((public/'crops').iterdir()))==1
    assert 'PRIVATE TEST NOTE' not in (public/'labels.csv').read_text(encoding='utf-8')
    # A copied dataset and no review queue still supply the original pixels and holdout group.
    isolated=data/'absent-review'; [(_,candidate,_)]=retrain.candidates('cells',data/'cells',isolated)
    assert candidate['label']=='water:shocked' and candidate['source']=='user-verified'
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


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp: exercise(Path(tmp))
