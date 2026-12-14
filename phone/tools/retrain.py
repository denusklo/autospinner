"""Fit and compare local 1-NN advisory models on a frozen benchmark. Never send input."""
import argparse
from collections import Counter
from contextlib import contextmanager
import json
from pathlib import Path
import re
import tempfile

import cv2
import numpy as np
import labelled
from review_queue import QuestionIndex, guard_data, item, sheet, state_hold
from match_portrait import nearest
from model_store import DATASETS, active, check, sha
from rune_data import digest, explicit, extended, records
from train_cell_classifier import features

KINDS=('cells','portraits')
CELL_HOLD={'gold-20261203-134922','enota7-20261203-112122','enota9-20261203-114650'}
PIN=Path(__file__).with_name('fixtures')/'feedback-holdout-v1.json'


def blob(obj): return json.dumps(obj,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode('utf-8')


def original(kind,data):
    result=[]; cache={}
    def filehash(path):
        if path not in cache: cache[path]=digest(Path(path))
        return cache[path]
    if kind=='cells':
        for r in records(data):
            if r['source']!='verified': continue  # A recognizer guess is not a training label.
            result.append((dict(run=r['run'],frame=r['frame_sha256'],label=r['base']+':'+r['variant'],
                                position=f"{r['col']},{r['row']}",source='verified-board'),data/r['crop']))
    else:
        from build_portrait_dataset import same_pass
        for p in sorted(data.glob('*/manifest.json')):
            for r in json.loads(p.read_bytes()):
                evaluation_only=r['run'].startswith('dismantle8b-')  # Frozen holdout, never a reference.
                if not r['name'] or not r['source']: continue
                if not evaluation_only and (not r['gallery'] or r.get('test_only') or not same_pass(r['run'],r['grid'],r['detail'])): continue
                dh=filehash(r['detail'])
                if r.get('ocr_detail_hash',dh)!=dh: raise ValueError('Portrait detail differs from the OCR evidence.')
                result.append((dict(run=r['run'],frame=filehash(r['grid']),detail_hash=dh,slot=str(r['slot']),
                                    label=r['name'],source=r['source'],crop_hash=r['crop_hash']),p.parent/r['crop']))
    samples=[]
    for meta,path in result:
        crop=cv2.imread(str(path)); size=180 if kind=='cells' else 116
        if crop is None or crop.shape!=(size,size,3): raise ValueError(f'Invalid crop {path}')
        h=sha(crop.tobytes()); meta.setdefault('crop_hash',h)
        if meta['crop_hash']!=h: raise ValueError(f'Changed crop: {path}')
        samples.append((meta,features(crop)))
    return samples


def held_indices(samples,kind):
    if kind=='cells': return {i for i,(r,_) in enumerate(samples) if r['run'] in CELL_HOLD}
    held={i for i,(r,_) in enumerate(samples) if r['run'].startswith(('dismantle8b-','cards2-'))}
    seen={samples[i][0]['label'] for i in held}
    for i,(r,_) in enumerate(samples):
        if r['label'] not in seen: seen.add(r['label']); held.add(i)
    return held


def overlaps(row,held,kind):
    keys=('run','frame','crop_hash') if kind=='cells' else ('frame','detail_hash','slot','crop_hash')
    if kind=='cells' and row.get('run_hash') in {labelled.group(h['run']) for h in held}: return True
    return any(row.get(k) and row[k]==h.get(k) for h in held for k in keys)


def score(kind,rows,x,held,y):
    if not rows or not held: raise ValueError('Empty training or evaluation set.')
    result={}; gallery=[dict(name=r['label'],vector=v,gallery=True) for r,v in zip(rows,x,strict=True)]
    for h,v in zip(held,y,strict=True):
        actual=h['label']
        if kind=='cells': pred=rows[int(np.argmin(np.linalg.norm(x-v,axis=1)))]['label']
        else: pred=nearest(v,gallery)[0]
        checks=[('overall',pred==actual),('class/'+actual,pred==actual)]
        if kind=='cells':
            b,var=extended(actual); pb,pv=extended(pred); checks.extend([('base/'+b,b==pb),('variant/'+var,var==pv)])
        for key,hit in checks:
            counts=result.setdefault(key,[0,0]); counts[0]+=int(hit); counts[1]+=1
    return result


def nondecreasing(old,new):
    return old.keys()==new.keys() and all(n[1]==old[k][1] and n[0]>=old[k][0] for k,n in new.items())


def snapshot(modeldir,kind):
    held=json.loads((modeldir/'holdout.json').read_bytes()); y=np.load(modeldir/'holdout.npy',allow_pickle=False)
    actual=split_pin(held,y)
    if actual!=json.loads(PIN.read_bytes())[kind]: raise ValueError(f'{kind}: fixed holdout changed. No promotion.')
    return held,y


def split_pin(rows,x): return dict(n=len(rows),labels=sha(blob(rows)),vectors=sha(np.ascontiguousarray(x).tobytes()))


def set_active(root,name):
    guard_data(root)
    temp=root/'ACTIVE.tmp'; temp.write_text(name+'\n',encoding='ascii'); temp.replace(root/'ACTIVE')


def publish(root,kind,rows,x,scores,parent,extra=None):
    guard_data(root)
    n=1+max((int(p.name[1:]) for p in root.iterdir() if re.fullmatch(r'v[1-9]\d*',p.name)),default=0); name=f'v{n}'
    with tempfile.TemporaryDirectory(dir=root) as temp:
        v=Path(temp)/name; v.mkdir(); extra={}
        if kind=='cells':
            pairs=[extended(r['label']) for r in rows]; b,var=zip(*pairs)
            extra=dict(version=1,base=b,variant=var,frame_hash=[r['frame'] for r in rows])
        np.savez_compressed(v/'model.npz',x=x,**extra); (v/'rows.json').write_bytes(blob(rows))
        (v/'scores.json').write_bytes(blob(dict(parent=parent,metrics=scores,benchmark='feedback-holdout-v1',**({'new_class_holdout':extra} if extra else {}))))
        (v/'hashes.json').write_bytes(blob({f:digest(v/f) for f in ('model.npz','rows.json','scores.json')}))
        v.rename(root/name); set_active(root,name)
    return name


def split(kind,data):
    samples=original(kind,data); idx=held_indices(samples,kind); held=[samples[i] for i in sorted(idx)]
    rows=[r for r,_ in held]; train=[(r,x) for i,(r,x) in enumerate(samples) if i not in idx and not overlaps(r,rows,kind)]
    return rows,np.stack([x for _,x in held]),[r for r,_ in train],np.stack([x for _,x in train])


def init(kind,data):
    root=data/'models'
    if (root/'ACTIVE').exists(): snapshot(root,kind); active(data); print(kind,'already initialized'); return
    held,y,rows,x=split(kind,data)
    if split_pin(held,y)!=json.loads(PIN.read_bytes())[kind]: raise ValueError('Source data differs from the frozen benchmark.')
    if any(root.glob('v[0-9]*')): raise ValueError('Missing active pointer on an existing model store.')
    (root/'holdout.json').write_bytes(blob(held)); np.save(root/'holdout.npy',y,allow_pickle=False)
    metrics=score(kind,rows,x,held,y); name=publish(root,kind,rows,x,metrics,None)
    print(kind,name,'baseline:',len(rows),'training;',metrics['overall'],'held out')


def admission(review,line):
    key=line['id']
    if not re.fullmatch('[0-9a-f]{64}',key): raise ValueError('Invalid review ID.')
    folder=review/'items'/key; raw=(folder/'item.json').read_bytes()
    if sha(raw)!=key: raise ValueError('Changed review context.')
    item=json.loads(raw); auto=item.get('auto'); manual=any(line.get(k) for k in ('label','source','evidence'))
    if not QuestionIndex(review).recognition(key,item) or line.get('answer') or line.get('source') in ('page-answer','user-chat'): return None
    if manual:
        label=line['label'].strip(); src=line['source']; evidence=line['evidence'].strip()
        if not label or not evidence or src not in ('visual','outcome','user'): raise ValueError('Give a trusted label and evidence.')
        if src=='user' and (line.get('who')!='user' or not line.get('time')): raise ValueError('Missing user attribution or time.')
        proof=(review/evidence).resolve()
        if not proof.is_file(): raise ValueError('The cited visual evidence file is missing.')
        evidence=f'{proof} sha256={digest(proof)}'
        if src=='outcome':
            # First-batch context and a separate cell annotation are both mandatory.
            out=item.get('outcome') or {}; agent=item.get('agent_board')
            if not (item['kind']=='cells' and out.get('phase')=='first' and out.get('counter') is not None and out['counter']==out.get('first') and
                    agent and all(agent[1:]) and ':'.join(agent[1:])==label and item.get('files',{}).get('board_evidence')):
                raise ValueError('A combo count or next board cannot establish a cell label.')
    elif auto:
        if item['kind']=='portraits' and not labelled.trusted_detail(item): return None
        label,src,evidence=auto['label'],auto['source'],auto['evidence']
    else: return None
    for k,v in item.get('file_hashes',{}).items():
        if digest(Path(item['files'][k]))!=v: raise ValueError('The evidence for this label changed.')
    if item['kind']=='portraits' and (digest(Path(item['files']['grid']))!=item['frame'] or
            ('detail' in item['files'] and digest(Path(item['files']['detail']))!=item['detail_hash'])):
        raise ValueError('The portrait grid or detail evidence changed.')
    kind=item['kind']; size=180 if kind=='cells' else 116
    if kind=='cells' and src=='user' and state_hold(line.get('state'),line.get('handling')): return None  # work order 86: stored, never a training class
    if kind=='cells':
        try: extended(label)  # A class the benchmark lacks is yielded: fit trains it for a user answer and refuses it otherwise.
        except ValueError:
            if src=='user': return None  # Retain the human rule, not a false training class.
            raise
    elif labelled.unknown_name(label) and src=='user': return None
    elif not label.strip() or labelled.unknown_name(label): raise ValueError('Expected a verified portrait name.')
    crop=cv2.imread(str(folder/'crop.png'))
    if crop is None or crop.shape!=(size,size,3) or sha(crop.tobytes())!=item['crop_hash']: raise ValueError('Changed review pixels.')
    row={k:item[k] for k in ('run','frame','crop_hash','detail_hash','slot') if k in item}
    if 'col' in item and 'row' in item:
        row.update(sample=labelled.sample_key(item),position=f"{item['col']},{item['row']}")
    return kind,dict(row,label=label,source=src,evidence=evidence,review_id=key),features(crop)


EXCLUDE=set()        # review IDs learn.py found in conflict: never imported, never trained on
HOLD_REASON={}       # review ID -> reason of the answers that the rule of the state names holds (work order 86; also in EXCLUDE)
EXCLUDE_PIXELS=set() # pixel hashes with conflicting answers: skipped in the portable catalogue too
OUTCOMES={}          # sample (or review ID) -> what fit did with that answer; learn.py reports it per answer
USER_SOURCES={'user'}|{k for k,v in labelled.SOURCES.items() if v=='user' and k!=labelled.WITHDRAWN}
EXTRA_MIN=4          # a NEW class (not in the frozen benchmark) with this many distinct samples keeps n//4 of them as its own holdout
EXTRA_FILES=('extra-holdout.json','extra-holdout.npy')
REFUSED={}           # review ID -> why an answer was not imported (reported by learn.py)


def candidates(kind, data, review):
    import learn  # lazy: learn imports retrain
    learn.set_exclusions(review)  # held answers and conflicts never train, however fit was started (CLI included)
    root=data.parent/'labelled'; local=[]
    done=labelled.catalogue(root,include_withdrawn=True)
    for line in sheet(review).values():
        info=item(review,line['id'])
        if info['kind']!=kind or line['id'] in EXCLUDE: continue
        known=done.get(labelled.sample_key(info)) if 'col' in info and 'row' in info else None
        # An answer already imported (same sample, same answer time) needs no second publish of its crop.
        if not (known and line.get('time') and known['time']==line['time']):
            try: labelled.persist(review,line,root)
            except ValueError as e: REFUSED[line['id']]=str(e); continue  # a refused answer is reported, not trained on
        local.append((line,info))
    portable=labelled.catalogue(root,include_withdrawn=True)
    yield from labelled.training(root,kind,skip=EXCLUDE_PIXELS)
    # Keep the v1 visual-only workflow local. Never replace a portable answer with a guess.
    for line,info in local:
        if portable and labelled.sample_key(info) in portable: continue
        entry=admission(review,line)
        if entry: yield entry


def same_observation(kind,old,new,review,portable):
    if old.get('review_id') and old['review_id']==new.get('review_id'): return True
    if not old.get('frame') or old['frame']!=new['frame']: return False
    key=old.get('sample')
    if not key and old.get('review_id') and (review/'items'/old['review_id']/'item.json').exists():
        context=item(review,old['review_id'])
        if 'col' in context and 'row' in context: key=labelled.sample_key(context)
    if key: return key==new.get('sample')
    if kind=='cells' and old.get('position'): return old['position']==new.get('position')
    if kind=='portraits' and old.get('slot') and old.get('detail_hash'):
        return old['slot']==new.get('slot') and old['detail_hash']==new.get('detail_hash')
    # Older portable model rows lack coordinates. Resolve only an unambiguous catalogue entry.
    if old.get('source') not in labelled.SOURCES or not old.get('run_hash'): return False
    keys={r['sample'] for r in portable.values() if r['frame']==old['frame'] and r['run_hash']==old['run_hash'] and r['pixel_hash']==old['crop_hash']}
    return keys=={new.get('sample')}


def extra_load(root):
    j,n=(root/f for f in EXTRA_FILES)
    if not (j.exists() and n.exists()): return [],None
    return json.loads(j.read_bytes()),np.load(n,allow_pickle=False)


def extra_save(root,rows,x):
    guard_data(root)
    for name in EXTRA_FILES:
        temp=root/('tmp-'+name)
        with temp.open('wb') as f:
            if name.endswith('.npy'): np.save(f,x,allow_pickle=False)
            else: f.write(blob(rows))
        temp.replace(root/name)


def note(r,status,reason='',**more):
    OUTCOMES[r.get('sample') or r.get('review_id') or r['crop_hash']]=dict(status=status,label=r['label'],reason=reason,**more)


def fit(kind,data,review):
    root=data/'models'; folder=active(data)
    if not folder: raise ValueError('Initialize the fixed benchmark first.')
    held,y=snapshot(root,kind); rows=json.loads((folder/'rows.json').read_bytes())
    with np.load(folder/'model.npz',allow_pickle=False) as model: x=model['x']
    old=score(kind,rows,x,held,y); known={}; pending={}; stats=Counter(); vectors=list(x); OUTCOMES.clear()
    parent_rows,parent_x=list(rows),x; before=Counter(r['label'] for r in rows)
    extra_rows,extra_x=extra_load(root) if kind=='cells' else ([],None); new_extra=[]
    # Import the latest answers before reconciling the parent. Class support gates additions, not removals.
    entries=list(candidates(kind,data,review))
    portable=labelled.catalogue(data.parent/'labelled',include_withdrawn=True); changed=0
    if kind=='portraits':
        answers={}
        for r in portable.values():
            if r['type']=='portrait' and r['verified_by']=='user': answers.setdefault(r['frame'],[]).append(r)
        keep=[]
        for i,oldrow in enumerate(rows):
            for r in answers.get(oldrow.get('frame'),()):
                if oldrow['label']!=r['card_name'] and same_observation(kind,oldrow,r,review,portable):
                    stats['withdrawn' if r['source']==labelled.WITHDRAWN else 'superseded']+=1
                    break
            else: keep.append(i)
        changed=len(rows)-len(keep)
        if changed: rows=[rows[i] for i in keep]; vectors=[vectors[i] for i in keep]
    for _,r,v in entries:
        if overlaps(r,held,kind): stats['held-out']+=1; note(r,'held','the crop is in the frozen benchmark holdout, so it never trains'); continue
        if any(r['crop_hash']==h['crop_hash'] or (r.get('sample') and r['sample']==h.get('sample')) for h in extra_rows): stats['held-out']+=1; note(r,'held','the crop is in the holdout of its new class, so it never trains'); continue
        if kind=='portraits' and not r.get('slot'):
            stats['unsupported class or missing slot']+=1; note(r,'not trainable','the portrait has no backpack slot'); continue
        if 'class/'+r['label'] not in old:
            if kind=='portraits':
                stats['unsupported class or missing slot']+=1; note(r,'not trainable','this card name is not in the frozen benchmark'); continue
            if r['source'] not in USER_SOURCES:
                stats['refused: new class needs a user answer']+=1
                note(r,'refused',f"'{r['label']}' is a new class and its source '{r['source']}' is not a user answer"); continue
            try: extended(r['label'])
            except ValueError as e: stats['not trainable']+=1; note(r,'not trainable',str(e)); continue
        pending.setdefault(r['crop_hash'],[]).append((r,v))
    for i,r in enumerate(rows): known.setdefault(r['crop_hash'],[]).append(i)
    # A new class with enough samples gives n//4 of them to its own holdout (the frozen benchmark cannot change).
    if kind=='cells':
        fresh={h:e for h,e in pending.items() if h not in known and 'class/'+e[0][0]['label'] not in old}
        for label in sorted({e[0][0]['label'] for e in fresh.values()}):
            mine=sorted(h for h,e in fresh.items() if e[0][0]['label']==label)
            have=sum(r['label']==label for r in extra_rows); total=len(mine)+before[label]+have
            give=max(total//EXTRA_MIN-have,0) if total>=EXTRA_MIN else 0
            for h in mine[:give]:
                first,vec=pending.pop(h)[0]; new_extra.append((first,vec))
                note(first,'held',f"moved into the holdout of new class '{label}' (it has {total} samples); it protects the class from now on",exemplars_before=before[label],exemplars_after=before[label])
    for h,entries in pending.items():
        if len({r['label'] for r,v in entries})!=1: raise ValueError('Conflicting labels for identical training pixels.')
        first,vec=entries[0]; stats['duplicate']+=len(entries)-1
        for r,_ in entries: note(r,'pending','')
        for r,_ in entries[1:]: note(r,'already trained','identical pixels of another answer of this class are one exemplar together')
        if h not in known:
            rows.append(first); vectors.append(vec); changed+=1; continue
        for i in known[h]:
            if rows[i]['label']==first['label']: stats['duplicate']+=1; note(first,'already trained','these exact pixels are already a training exemplar of this class'); continue
            match=next(((r,v) for r,v in entries if same_observation(kind,rows[i],r,review,portable)),None)
            if not match: raise ValueError('Conflicting labels for identical training pixels from independent samples.')
            rows[i],vectors[i]=match; stats['corrected']+=1; changed+=1
    def finish(status,why):
        after=Counter(r['label'] for r in rows)
        for o in OUTCOMES.values():
            if o['status']=='pending':
                o.update(status=status,reason=why,exemplars_before=before[o['label']],exemplars_after=after[o['label']] if status=='trained' else before[o['label']])
    def save_extra():
        if new_extra:
            old_x=[extra_x[i] for i in range(len(extra_rows))] if extra_rows else []
            extra_save(root,extra_rows+[r for r,_ in new_extra],np.stack(old_x+[v for _,v in new_extra]))
    if not changed:
        finish('not trained','nothing to change'); save_extra()
        print(kind,'no eligible new labels.',dict(stats)); return False
    if not vectors: raise ValueError('No training observations remain after applying current answers.')
    x=np.stack(vectors); new=score(kind,rows,x,held,y); ok=nondecreasing(old,new); extra_score=None
    if extra_rows:  # a new class that already has a holdout must not regress either
        was=score(kind,parent_rows,parent_x,extra_rows,extra_x); extra_score=score(kind,rows,x,extra_rows,extra_x)
        if not nondecreasing(was,extra_score): ok=False
    elif new_extra: extra_score=score(kind,rows,x,[r for r,_ in new_extra],np.stack([v for _,v in new_extra]))
    decision=dict(parent=folder.name,eligible=changed,promote=ok,metrics=new,skipped=stats)
    with (root/'decisions.jsonl').open('ab') as f: f.write(blob(decision)+b'\n')
    print(kind,'eligible',changed,'overall',old['overall'],'->',new['overall'],'regressions',[k for k in old if new[k][0]<old[k][0]])
    if ok: finish('trained','promoted'); save_extra(); print('Published',publish(root,kind,rows,x,new,folder.name,extra_score))
    else: finish('not trained','the candidate model regressed on a protected holdout, so it was not promoted (the answer is kept)')
    return ok


@contextmanager
def locked(data):
    root=data/'models'; root.mkdir(parents=True,exist_ok=True); lock=root/'updating.lock'
    with lock.open('x'): pass
    try: yield
    finally: lock.unlink()


def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('action',choices=['init','fit','rollback']); p.add_argument('--kind',choices=KINDS); p.add_argument('--version'); a=p.parse_args()
    if a.action=='rollback' and not (a.kind and re.fullmatch(r'v[1-9]\d*',a.version or '')): p.error('Rollback requires --kind and --version vN.')
    if a.version and a.action!='rollback': p.error('--version is for rollback only.')
    for k in ([a.kind] if a.kind else KINDS):
        data=DATASETS/k
        with locked(data):
            if a.action=='init': init(k,data)
            elif a.action=='fit': fit(k,data,DATASETS/'review')
            else:
                root=data/'models'; snapshot(root,k); check(root/a.version); set_active(root,a.version); print(k,'restored',a.version)


if __name__=='__main__': main()
