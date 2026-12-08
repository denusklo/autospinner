"""Offline regression tests for shadow comparisons, manual appends, and portrait identity."""
import json
from pathlib import Path
import tempfile
from unittest.mock import patch

import cv2
import numpy as np
import build_portrait_dataset as bp
from match_portrait import nearest, vector
from eval_portraits import evaluate
from portrait_archive import archive_pairs, FULL, CARDS, CARDS2, D8, position
from rune_data import append_board, cells, frame, records
from shadow_board import UNSCORED, board_labels, detected, observe
from train_cell_classifier import DATA, features
import ocr_cache

ocr_cache.install()  # OCR model output replayed from the committed fixture (see ocr_cache.py)


def refused(fn,*args):
    try: fn(*args)
    except ValueError: pass
    else: raise AssertionError(f'{fn} accepted invalid input')


def boards(tmp):
    log=bp.ARCHIVE/'arena-run-20261203-192938/fire-plan.log'
    lines=log.read_text(encoding='utf-8'); result=detected(lines)
    assert len(result)==30 and result[0]==('Light','light',None) and result[29][0]=='Heart'
    prefix='[TOS] BOARD_ROW'; raw='\n'.join(f'{prefix}{i}=Fire,Heart,Water,Light^,Shock?,Hurricane' for i in range(5))
    assert detected(raw)[4:6]==[('Shock?',None,'shocked'),('Hurricane',None,UNSCORED)]
    for bad in (raw+raw,raw[:-4],raw.replace('ROW2','ROW3'),lines+lines,lines.replace('r3    |','r0    |',1),
                lines.split('[TOS] BOARD — AFTER')[1],lines.replace('Heart','B0GUS'),raw.replace('Fire,Heart,','Fire,')):
        refused(detected,bad)
    reader=bp.screen.read_frame; src=bp.ARCHIVE/'enota4-20261203-001504/w1.png'
    im=reader(src); parts=list(cells(im)); assert len(parts)==30 and all(p.shape==(180,180,3) for p in parts)
    assert np.array_equal(parts[0],im[1240:1420,:180]) and np.array_equal(parts[-1],im[1960:2140,900:1080])
    data=tmp/'cells';data.mkdir(); header=(DATA/'manifest.csv').read_text(encoding='utf-8').splitlines()[0]
    (data/'manifest.csv').write_text(header+'\n',encoding='utf-8'); board=tmp/'board.txt'
    board.write_text('\n'.join([' '.join(['light:normal']*6)]*5)); append_board(data,src,board)
    before=(data/'manual.csv').read_bytes(); refused(append_board,data,src,board); assert (data/'manual.csv').read_bytes()==before
    rows=records(data); assert len(rows)==30 and all(np.array_equal(reader(data/r['crop']),p) for r,p in zip(rows,parts))
    board.write_text('w g\n'); refused(append_board,data,src,board); assert (data/'manual.csv').read_bytes()==before
    y=tmp/'board2.txt'; y.write_text('\n'.join(['0,W^,hx!,d!,g*,w']*5)); ref=board_labels(y,'no training match',data)
    assert ref[:4]==[('0','water',None),('W^','water','shocked'),('hx!',None,'no_dissolve'),('d!',None,UNSCORED)]
    np.savez(data/'model.npz',version=1,x=[features(parts[0])],base=['fire'],variant=['normal'],frame_hash=['unseen'])
    l=tmp/'raw.log'; l.write_text(raw); obs=observe(src,y,l,data); assert len(obs['cells'])==30 and not obs['in_training']
    cmp=obs['comparisons']; assert cmp['verified']['compared']==20 and cmp['recognizer']['compared']==25
    q=cmp['verified']['disagreements'][0]; assert q['references']=={'verified':'0','recognizer':'Fire'} and np.array_equal(parts[0],reader(data/q['crop']))
    half=tmp/'half.png'; cv2.imwrite(str(half),cv2.resize(im,(540,1170))); refused(frame,half)
    assert len(observe(half,data=data)['cells'])==30; lines=(data/'shadow.jsonl').read_text().splitlines(); assert len(lines)==2 and json.loads(lines[0])==obs
    logs_before=(data/'shadow.jsonl').read_bytes(); l.write_text('incomplete'); refused(observe,src,None,l,data)
    assert (data/'shadow.jsonl').read_bytes()==logs_before
    refused(observe,src,None,log,data)  # Archived Fire plan, not independent capture evidence.
    for command in ('node phone/autospin.js --board=input.txt --check','[TOS] CELL_OVERRIDE=(0,0) Fire -> Dark'):
        l.write_text(command+'\n'+raw); refused(observe,src,None,l,data)
    assert (data/'shadow.jsonl').read_bytes()==logs_before
    def overlay(token):
        l.write_text('\n'.join(f'{prefix}{i}='+','.join([token]*6) for i in range(5)))
        return observe(src,None,l,data)['comparisons']['recognizer']
    blocked=overlay('Fire%'); assert blocked['agree']==0 and len(blocked['disagreements'])==30
    assert all(d['reference_variant']=='no_dissolve' for d in blocked['disagreements'])
    for token in ('Fire&','Fire^%'):
        unclear=overlay(token); assert unclear['compared']==unclear['agree']==0 and len(unclear['unscored'])==30
        assert all((data/d['crop']).is_file() for d in unclear['unscored'])
    np.savez(data/'model.npz',version=1,x=[features(parts[0])],base=['fire'],variant=['no_dissolve'],frame_hash=['unseen'])
    assert overlay('Fire%')['agree']==30
    print('PASS: detected/raw boards, invalid and post-drag blocks, crop boundaries, duplicate-safe append, confidence and disagreement evidence.')


def portraits(tmp):
    im=np.zeros((2340,1080,3),np.uint8)
    for c in range(5):
        for r in range(7):
            x,y=bp.center(c,r); im[y,x]=[c+1,r+1,77]
            crop=bp.portrait(im,c,r); assert crop.shape==(116,116,3) and crop[58,58].tolist()==[c+1,r+1,77]
    for c,r,y in [(5,0,None),(-1,0,None),(0,7,None),(0,0,100),(0,0,2010)]: refused(bp.center,c,r,y)
    refused(bp.portrait,im[::2,::2],0,0); refused(position,222,561); assert position(960,1812)==(4,6)
    pairs=dict(archive_pairs()); assert [len(pairs[k]) for k in (FULL,D8,CARDS,CARDS2)]==[131,8,1,10]
    assert all(p['test_only'] for p in pairs[D8]); assert len({p['verified_name'] for p in pairs[FULL]})==57
    pair=pairs[CARDS][0]; assert (pair['col'],pair['row'])==(0,1)
    crop=bp.portrait(bp.screen.read_frame(pair['grid']),0,1); assert len(vector(crop))==432
    from hashlib import sha256
    nearest_zero=dict(vector=np.zeros(1),name='A',gallery=True)
    assert nearest(np.array([.45]),[nearest_zero])==('A',.45)
    assert nearest(np.array([.450001]),[nearest_zero])[0]=='unknown'
    assert nearest(np.zeros(1),[nearest_zero,dict(nearest_zero,name='B')])[0]=='unknown'
    assert nearest(np.zeros(1),[dict(nearest_zero,gallery=False)])==('unknown',None); refused(nearest,np.zeros(1),[],float('nan'))
    refused(vector,im)
    q=dict(nearest_zero,run='query',grid='g',detail='d',slot='1',crop_hash='h')
    other=dict(q,run='refs',grid='g2',detail='d2',slot='2',crop_hash='h2')
    excluded=[dict(other,**{field:q[field]}) for field in ('grid','detail','slot','crop_hash')]
    independent=evaluate([q,*excluded],'query',['refs']); assert independent['unknown']==1 and independent['covered']==0
    assert evaluate([q,*excluded,other],'query',['refs'])['correct']==1
    ds=tmp/'gallery'; fake=dict(ocr_name='test',ocr_lv=None,ocr_no=None)
    with patch.object(bp,'label_detail',return_value=fake):
        out=bp.build('test',[dict(pair,verified_name=None,source=None)],None,ds)
        assert not out[0]['gallery'] and out[0]['crop_hash']==sha256(crop.tobytes()).hexdigest()
        assert out[0]['ocr_detail_hash']==sha256(Path(pair['detail']).read_bytes()).hexdigest()
        refused(bp.build,'missing-slot',[dict(pair,slot=None)],None,ds); assert not (ds/'missing-slot').exists()
        refused(bp.build,'test',[pair],None,ds)
        refused(bp.build,'unproven',[dict(pair,source=None)],None,ds); assert not (ds/'unproven').exists()
        refused(bp.build,'repeated',[pair,pair],None,ds); assert not (ds/'repeated').exists()
    # Verify the two detail layouts on original pixels. A grid must not supply name/No./Lv readings.
    engine=bp.screen.engine(); d=bp.label_detail(engine,bp.screen.read_frame(pair['detail']),'detail')
    assert d==dict(ocr_name='銀曉信徒',ocr_no=549,ocr_lv='15/30'); refused(bp.label_detail,engine,bp.screen.read_frame(pair['grid']),'detail')
    material=bp.label_detail(engine,bp.screen.read_frame(pairs[CARDS2][0]['detail']),'detail')
    assert material['ocr_no']==2372 and material['ocr_lv']=='1 MAX'
    popup=bp.label_detail(engine,bp.screen.read_frame(pairs[FULL][0]['detail']),'popup')
    assert popup['ocr_name'] and popup['ocr_no'] is None and popup['ocr_lv']=='1'
    print('PASS: archived grid/detail joins, bounds, two OCR layouts, nullable labels, threshold boundary, ties and gallery admission.')


if __name__=='__main__':
    with tempfile.TemporaryDirectory(dir=bp.ROOT) as t:
        boards(Path(t)); portraits(Path(t))
