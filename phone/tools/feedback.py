"""Collect review evidence from saved turns and backpack passes. Never send input."""
import argparse
import csv
from functools import lru_cache
import json
from pathlib import Path
import re
import unicodedata

import cv2
import numpy as np
from build_portrait_dataset import ARCHIVE, detail_ocr, inventory_slot, portrait, screen
from match_portrait import advisory_gallery, nearest
from model_store import DATASETS, rune_path, sha
from rune_data import cells, digest, frame
from review_queue import FIELDS as LABEL_FIELDS, register, store
from shadow_board import UNSCORED, board_labels, detected, independent_detected
from train_cell_classifier import features

REVIEW=DATASETS/'review'
MIN_SIM=.70  # Review threshold, not a calibrated probability.


def local(root, name):
    p=(root/name).resolve()
    if not p.is_relative_to(root.resolve()) or not p.is_file(): raise ValueError(f'Not a file in {root}: {name}')
    return p


def csv_rows(path):
    with path.open(encoding='utf-8-sig',newline='') as f: return list(csv.DictReader(f))


def predict(im, model):
    out=[]
    for crop in cells(im):
        distance=np.linalg.norm(model['x']-features(crop),axis=1); i=int(distance.argmin())
        out.append((str(model['base'][i]),str(model['variant'][i]),float(1/(1+distance[i]))))
    return out


def combo(rows):
    vals=set(); numbers=[]; captions=[]
    for text,score,x,y in rows:
        if score<.75: continue
        text=unicodedata.normalize('NFKC',text).strip()
        m=re.fullmatch(r'(\d{1,2})\s*combos?\s*!*',text,re.I)
        if m: vals.add(int(m[1]))
        elif re.fullmatch(r'\d{1,2}',text): numbers.append((int(text),x,y))
        elif re.fullmatch(r'combos?\s*!*',text,re.I): captions.append((x,y))
    for x,y in captions:
        vals.update(n for n,u,v in numbers if 0<x-u<=300 and abs(y-v)<=85)
    return vals.pop() if len(vals)==1 else None


def outcome(plan, post_rows, after_bases, first_only=False):
    solves=re.findall(r'^\[TOS\] SOLVE .*?\bfirst=(\d+)\b.*?\bcombos=(\d+)\b',plan,re.M)
    cleared=re.findall(r'^\[TOS\] FIRST_WAVE_CLEARED=([^\r\n]*)',plan,re.M)
    if len(solves)!=1 or len(cleared)!=1: raise ValueError('Expected one solve and one first-batch clearance.')
    tokens=cleared[0].split()
    if len(set(tokens))!=len(tokens) or not all(re.fullmatch('[0-5],[0-4]',p) for p in tokens): raise ValueError('Invalid clearance list.')
    first,total=map(int,solves[0]); actual=combo(post_rows)
    flags=[]
    if actual is None: flags.append('combo-unreadable')
    elif actual!=(first if first_only else total): flags.append('combo-disagreement')
    # Colors after gravity/refill do not identify the cleared runes. Store a comparison, not labels.
    observed=None
    marker='[TOS] BOARD — AFTER DRAG, BEFORE DISSOLVE'
    if plan.count(marker)==1:
        predicted=detected('[TOS] BOARD — DETECTED'+plan.split(marker)[1])
        observed=[f'{i%6},{i//6}' for i,((_,base,_),b) in enumerate(zip(predicted,after_bases,strict=True)) if base and b!='unknown' and base!=b]
        if set(observed)!=set(tokens): flags.append('post-layout-review')
    else: flags.append('post-layout-uncomparable')
    return dict(first=first,total=total,predicted_clear=tokens,counter=actual,phase='first' if first_only else 'unspecified',
                post_bases=after_bases,post_base_differences=observed,flags=flags)


def record(review, crop, meta):
    review=store(review)
    meta=dict(meta,crop_hash=sha(crop.tobytes()))
    blob=json.dumps(meta,sort_keys=True,ensure_ascii=False).encode('utf-8'); key=sha(blob)
    dest=review/'items'/key; dest.mkdir(parents=True,exist_ok=True)
    if not (dest/'item.json').exists():
        if not cv2.imwrite(str(dest/'crop.png'),crop): raise OSError(dest)
        (dest/'item.json').write_bytes(blob)
    return key


def examine_turn(root, spec, review, reader, model, model_hash, data):
    paths={k:local(root,spec[k]) for k in ('pre','board','recognizer','plan','post','board_evidence') if spec.get(k)}
    if ('plan' in paths)!=('post' in paths): raise ValueError('Pair a plan with its own post frame.')
    if 'recognizer' in paths and 'plan' in paths and digest(paths['recognizer'])==digest(paths['plan']):
        raise ValueError('A solver plan can echo --board. Supply an independent capture log.')
    pre=paths['pre']; im=frame(pre,True); h=digest(pre); pred=predict(im,model); refs=agent=None
    if 'recognizer' in paths:
        text=paths['recognizer'].read_text(encoding='utf-8-sig')
        refs=independent_detected(text)
    if 'board' in paths: agent=board_labels(paths['board'],h,data)
    result=None
    if 'post' in paths:
        post=frame(paths['post'],True); after=predict(post,model)
        counter_rows=screen.rows(reader(),post[1880:2135,540:1080],540,1880)
        result=outcome(paths['plan'].read_text(encoding='utf-8-sig'),counter_rows,[b for b,_,_ in after],spec.get('phase')=='first')
    origin=str(pre.relative_to(ARCHIVE.resolve()).parts[0]) if pre.is_relative_to(ARCHIVE.resolve()) else root.name
    context=dict(run=origin,frame=h,files={k:str(p) for k,p in paths.items()},file_hashes={k:digest(p) for k,p in paths.items()},model=model_hash)
    ids=[]; spots=[]
    for i,(crop,(b,v,sim)) in enumerate(zip(cells(im),pred,strict=True)):
        flags=list(result['flags']) if result else []; auto=None; rb=refs[i] if refs else None; ab=agent[i] if agent else None
        if b=='unknown' or sim<MIN_SIM: flags.append('low-or-unknown')
        if rb and rb[2]==UNSCORED: flags.append('recognizer-overlay-unscored')
        elif rb and (rb[1] not in (None,b) or rb[2] not in (None,v)): flags.append('recognizer-vs-shadow')
        if ab and ab[2]==UNSCORED: flags.append('board-overlay-unscored')
        elif ab and (ab[1] not in (None,b) or ab[2] not in (None,v)): flags.append('board-vs-shadow')
        correction=bool(rb and ab and any(x and y and x!=y for x,y in zip(rb[1:],ab[1:])))
        if correction: flags.append('board-vs-recognizer')
        if ab and ab[1] and ab[2] not in (None,UNSCORED) and 'board_evidence' in paths:
            auto=dict(label=':'.join(ab[1:]),source='verified-board',evidence=str(paths['board_evidence']))
        meta=dict(context,kind='cells',col=i%6,row=i//6,flags=flags or ['auto-spot-check'],outcome=result,
                  predicted=[b,v],similarity=sim,recognizer=rb,agent_board=ab,auto=auto)
        if flags: ids.append(record(review,crop,meta))
        elif auto: spots.append((sha(f'{h}:{i}'.encode()),crop,meta))
    for _,crop,meta in sorted(spots,key=lambda p:p[0])[:2]: ids.append(record(review,crop,meta))
    return ids


def turns(root):
    spec=root/'feedback-turns.csv'
    if spec.exists(): return csv_rows(spec)
    result=[]
    for pre in sorted(root.rglob('*.png')):
        if not (pre.name=='ref.png' or pre.name.endswith('-ref.png')): continue
        prefix=pre.name[:-len('ref.png')]; p=pre.parent
        def pick(*names):
            found=[p/(prefix+n) for n in names if (p/(prefix+n)).is_file()]
            if len(found)>1: raise ValueError(f'Ambiguous partners for {pre}. Supply feedback-turns.csv.')
            return str(found[0].relative_to(root)) if found else ''
        plan=pick('plan.log'); post=pick('post.png','after.png')
        result.append(dict(pre=str(pre.relative_to(root)),board=pick('board.txt'),recognizer=pick('recognizer.log'),
                           plan=plan if post else '',post=post if plan else ''))
    return result


def examine_portraits(root, review, reader, data):
    from build_portrait_dataset import center
    from model_store import active
    manifest=data/root.name/'manifest.json'; pairs=root/'feedback-portraits.csv'
    if pairs.exists(): entries=csv_rows(pairs)
    elif manifest.exists(): entries=json.loads(manifest.read_bytes())
    else: return []
    gallery=advisory_gallery(data); current=active(data); ids=[]; spots=[]
    for r in entries:
        slot=inventory_slot(r.get('slot'))
        if r.get('test_only'): continue
        eligible=pairs.exists() or r['gallery'] is True
        if not eligible and r.get('name') and r.get('ocr_name'): continue  # Legacy evaluation pair.
        grid=local(root,r['grid']); detail=Path(r['detail']).resolve()
        if pairs.exists(): detail=local(root,r['detail'])
        if detail==grid or not detail.is_relative_to(root.resolve()): continue  # Evaluation only.
        col,row=int(r['col']),int(r['row']); y=int(r['center_y']) if r.get('center_y') else None
        crop=portrait(screen.read_frame(grid),col,row,y); gh=digest(grid); ch=sha(crop.tobytes())
        if not pairs.exists() and r['crop_hash']!=ch: raise ValueError('Portrait crop differs from reviewed manifest.')
        if not pairs.exists() and r.get('ocr_detail_hash'):
            dh=digest(detail)
            if dh!=r['ocr_detail_hash']: raise ValueError('Portrait detail differs from the OCR evidence.')
            ocr=r['ocr_name']
        else:
            dh,reading=detail_ocr(reader(),detail,r.get('layout') or 'detail'); ocr=reading['ocr_name']
        candidates=[q for q in gallery if q.get('crop_hash')!=ch and str(q.get('slot') or '')!=slot and q.get('frame')!=gh and q.get('detail_hash')!=dh
                    and q.get('grid')!=str(grid) and q.get('detail')!=str(detail)] if slot else []
        label,d=nearest(features(crop),candidates)
        agrees=label!='unknown' and ocr and screen.normalize(ocr)==screen.normalize(label)
        verified=r.get('verified_name') if pairs.exists() else r.get('name'); evidence=r.get('source')
        auto=None
        if eligible and verified and ocr and verified==ocr and evidence and (pairs.exists() or r['ocr_name']==ocr):
            if pairs.exists(): evidence=str(local(root,evidence))
            auto=dict(label=verified,source='verified-detail',evidence=evidence)
        meta=dict(kind='portraits',run=root.name,frame=gh,detail_hash=dh,ocr_detail_hash=dh,gallery_eligible=eligible,slot=slot,col=col,row=row,
            center_y=center(col,row,y)[1],files=dict(grid=str(grid),detail=str(detail)),ocr=ocr,predicted=label,distance=d,
            model=current.name if current else 'legacy',flags=['auto-spot-check' if agrees else 'portrait-unknown' if label=='unknown' else 'portrait-vs-detail'],auto=auto)
        if not agrees: ids.append(record(review,crop,meta))
        elif auto: spots.append((sha((gh+ch).encode()),crop,meta))
    for _,crop,meta in sorted(spots,key=lambda p:p[0])[:2]: ids.append(record(review,crop,meta))
    return ids


def collect(root, data=DATASETS):
    root=root.resolve(); review=data/'review'; review.mkdir(parents=True,exist_ok=True)
    @lru_cache(maxsize=1)
    def reader(): return screen.engine()
    ids=[]; plan=turns(root)
    if plan:
        path=rune_path(data/'cells'); h=digest(path)
        with np.load(path,allow_pickle=False) as src: model={k:src[k] for k in ('x','base','variant')}
        for spec in plan: ids.extend(examine_turn(root,spec,review,reader,model,h,data/'cells'))
    ids.extend(examine_portraits(root,review,reader,data/'portraits'))
    if not plan and not (root/'feedback-portraits.csv').exists() and not (data/'portraits'/root.name/'manifest.json').exists():
        raise ValueError('No paired turns or portraits. Supply an evidence CSV in the run folder.')
    added=register(review,ids)
    print(f'{root.name}: {len(set(ids))} review crops, {added} new rows. No model update.')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('run',type=Path); collect(p.parse_args().run)
