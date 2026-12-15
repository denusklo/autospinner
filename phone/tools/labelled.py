"""Portable verified game crops. Full screens, private notes, and guesses stay local."""
import argparse
import csv
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import struct
import tempfile
import warnings
import unicodedata

from review_queue import BASES, HANDLING, REVIEW, QuestionIndex, item, rune_label, sheet, state_hold, state_names

FIELDS=('crop','type','state','handling','card_name','source','verified_by','time','remarks',
        'sample','run_hash','frame','detail_hash','slot','pixel_hash','png_hash')
WITHDRAWN='user-withdrawn'
RUNE_PAGE='rune-page-verified'
SOURCES={WITHDRAWN:'user',RUNE_PAGE:'user','user-verified':'user','outcome-verified':'visual+outcome','ocr-detail-verified':'visual+OCR'}
LIMIT=50_000_000


def sha(b): return sha256(b).hexdigest()

def group(s): return sha(s.encode('utf-8'))


def sample_key(i):
    return group(f"{i['kind']}:{i['frame']}:{i['col']},{i['row']}:{i.get('center_y','')}")

def size_check(root,limit=LIMIT):
    size=sum(p.stat().st_size for p in root.rglob('*') if p.is_file())
    if size>limit: warnings.warn(f'Labelled dataset exceeds 50 MB: {size:,} bytes.',stacklevel=2)
    return size


def text(value,limit=160):
    if (not value or len(value)>limit or not value.isprintable() or value.strip()!=value or
            value[0] in '=+@-' or any(s in value for s in ('/','\\','://','@','<','>'))):
        raise ValueError('Use a game name, not a path, URL, or private note.')
    return value


def unknown_name(name): return unicodedata.normalize('NFKC',name).strip().casefold()=='unknown'


def trusted_detail(i):
    from build_portrait_dataset import same_pass
    auto=i.get('auto') or {}; detail=i['files'].get('detail')
    return bool(not i.get('test_only') and i.get('gallery_eligible') is True and detail and same_pass(i['run'],i['files']['grid'],detail)
            and i.get('ocr_detail_hash') and i['ocr_detail_hash']==i.get('detail_hash')
            and auto.get('source')=='verified-detail' and auto.get('evidence') and i.get('ocr')==auto.get('label') and i.get('ocr'))


def validate(r):
    if set(r)!=set(FIELDS) or any(not isinstance(v,str) for v in r.values()): raise ValueError('Unexpected fields in a labelled row.')
    for k in ('sample','run_hash','frame','pixel_hash','png_hash'):
        if not re.fullmatch('[0-9a-f]{64}',r[k]): raise ValueError('Invalid labelled fingerprint: '+k)
    if r['detail_hash'] and not re.fullmatch('[0-9a-f]{64}',r['detail_hash']): raise ValueError('Invalid detail fingerprint.')
    if r['crop']!=f"crops/{r['png_hash']}.png" or r['source'] not in SOURCES or SOURCES[r['source']]!=r['verified_by']:
        raise ValueError('Invalid labelled path or provenance.')
    if r['slot'] and not re.fullmatch('[1-9]\\d{0,5}',r['slot']): raise ValueError('Invalid backpack slot.')
    if datetime.fromisoformat(r['time']).utcoffset() is None: raise ValueError('Use a timestamp with an offset.')
    if not re.fullmatch(r'Grid position [0-5],[0-6]\.',r['remarks']): raise ValueError('Keep private remarks in the local queue.')
    if r['type']=='portrait':
        if r['source']==RUNE_PAGE: raise ValueError('A rune page answer cannot identify a portrait.')
        if r['source']=='outcome-verified': raise ValueError('A battle outcome cannot identify a portrait.')
        if r['state'] or r['handling']: raise ValueError('Unexpected rune fields on a portrait.')
        if r['source']==WITHDRAWN:
            if r['card_name']: raise ValueError('A withdrawal cannot contain a name.')
        elif unknown_name(text(r['card_name'])): raise ValueError('Expected a verified card name.')
        if r['source']=='ocr-detail-verified' and not r['detail_hash']: raise ValueError('Missing card detail.')
    else:
        if r['source'] in ('ocr-detail-verified',WITHDRAWN) or r['type'] not in BASES or r['card_name'] or r['handling'] not in HANDLING:
            raise ValueError('Invalid verified rune label.')
        for name in state_names(r['state']): text(name,80)


def catalogue(root,*,include_withdrawn=False):
    path=root/'labels.csv'
    if not path.exists(): return {}
    result={}
    with path.open(encoding='utf-8',newline='') as f:
        reader=csv.DictReader(f)
        if tuple(reader.fieldnames or ())!=FIELDS: raise ValueError('Unexpected labelled CSV columns.')
        for r in reader:
            validate(r)
            if r['sample'] in result: raise ValueError('Duplicate labelled sample.')
            result[r['sample']]=r
    return result if include_withdrawn else {k:r for k,r in result.items() if r['source']!=WITHDRAWN}


def image(root,r):
    validate(r); p=(root/r['crop']).resolve()
    if not p.is_relative_to(root.resolve()): raise ValueError('Invalid labelled crop path.')
    raw=p.read_bytes(); n=116 if r['type']=='portrait' else 180
    if (sha(raw)!=r['png_hash'] or not raw.startswith(b'\x89PNG\r\n\x1a\n') or raw[12:16]!=b'IHDR' or
            raw[16:24]!=struct.pack('>II',n,n)): raise ValueError('Labelled crop changed.')
    # The exporter writes only RGB pixels. Do not accept comments, metadata, or trailing data.
    offset=8; chunks=[]
    while offset+12<=len(raw):
        length=int.from_bytes(raw[offset:offset+4],'big'); kind=raw[offset+4:offset+8]
        if kind not in (b'IHDR',b'IDAT',b'IEND') or offset+12+length>len(raw): raise ValueError('Unexpected labelled PNG chunk.')
        chunks.append(kind); offset+=12+length
        if kind==b'IEND': break
    if offset!=len(raw) or chunks[:1]!=[b'IHDR'] or set(chunks[1:-1])!={b'IDAT'} or chunks[-1:]!=[b'IEND']:
        raise ValueError('Unexpected labelled PNG data.')
    return raw


def put(root,r,raw):
    from review_queue import guard_data; guard_data(root)
    validate(r); root.mkdir(parents=True,exist_ok=True); lock=root/'writing.lock'
    with lock.open('x'): pass
    try:
        rows=catalogue(root,include_withdrawn=True); old=rows.get(r['sample'])
        # Former custom states can move in checkbox order when they become named choices.
        # Compare their meanings without rewriting an existing CSV or dropping any marks.
        def identity(row):
            states=frozenset(state_names(row['state'])) if row['type']!='portrait' else frozenset()
            return row['type'],states,row['card_name']
        if old:
            image(root,old)
            same=identity(r)==identity(old) and r['handling']==old['handling']
            if old['pixel_hash']!=r['pixel_hash']: raise ValueError('Verified pixels changed.')
            if old['verified_by']=='user' and r['verified_by']!='user': return False
            if old['verified_by']==r['verified_by']=='user':
                incoming,previous=(datetime.fromisoformat(row['time']) for row in (r,old))
                if incoming<previous: return False
                if incoming==previous:
                    if not same: raise ValueError('Two different user answers have the same verification time.')
                    if (old['source'],r['source'])!=('user-verified',RUNE_PAGE): return False
            elif same and r['verified_by']!='user': return False
            if not same and r['verified_by']!='user': raise ValueError('Verified labels disagree. Ask the user.')
            # Keep the original PNG when the encoder version changes.
            r=dict(r,crop=old['crop'],png_hash=old['png_hash'])
        for other in rows.values():
            if WITHDRAWN in (other['source'],r['source']): continue  # A withdrawal applies to its sample, not to every identical crop.
            if other is not old and other['pixel_hash']==r['pixel_hash'] and identity(other)!=identity(r):
                raise ValueError('Conflicting labels for identical pixels. Resolve before publication.')
        p=root/r['crop']; p.parent.mkdir(exist_ok=True)
        if not p.resolve().is_relative_to(root.resolve()): raise ValueError('Invalid labelled crop destination.')
        with tempfile.TemporaryDirectory(dir=root) as t:
            staged=Path(t)/'labels.csv'; rows[r['sample']]=r
            with staged.open('w',encoding='utf-8',newline='') as out:
                w=csv.DictWriter(out,fieldnames=FIELDS,lineterminator='\n'); w.writeheader(); w.writerows(rows[k] for k in sorted(rows))
            fresh=not p.exists()
            if fresh:
                tmp=Path(t)/'crop.png'; tmp.write_bytes(raw); tmp.rename(p)
            else: image(root,r)
            try: os.replace(staged,root/'labels.csv')
            except OSError:
                if fresh: p.unlink()
                raise
        size_check(root); return True
    finally: lock.unlink()


def publish_crop(root,i,path,*,base,state,handling,name,source,when):
    # Only the selected interior may cross into Git. Re-encode pixels to discard PNG metadata.
    import cv2
    import numpy as np
    from build_portrait_dataset import portrait, screen
    from rune_data import cells,digest,frame
    card=i['kind']=='portraits'; x,y=i['col'],i['row']; src=Path(i['files']['grid' if card else 'pre'])
    if digest(src)!=i['frame']: raise ValueError('Source frame changed.')
    if card:
        if 'detail' in i['files'] and digest(Path(i['files']['detail']))!=i['detail_hash']: raise ValueError('Card detail changed.')
        expected=portrait(screen.read_frame(src),x,y,i['center_y'])
    else:
        if not (0<=x<6 and 0<=y<5): raise ValueError('Invalid rune position.')
        expected=list(cells(frame(src,True)))[6*y+x]
    crop=cv2.imread(str(path)); ph=sha(expected.tobytes())
    if crop is None or not np.array_equal(expected,crop) or ph!=i['crop_hash']: raise ValueError('Crop does not match the verified source position.')
    ok,png=cv2.imencode('.png',expected)
    if not ok: raise ValueError('Cannot encode verified crop.')
    raw=png.tobytes(); h=sha(raw); sample=sample_key(i)
    r=dict(crop=f'crops/{h}.png',type=base,state=state,handling=handling,card_name=name,source=source,verified_by=SOURCES[source],
           time=when,remarks=f'Grid position {x},{y}.',sample=sample,run_hash=group(i['run']),frame=i['frame'],detail_hash=i.get('detail_hash',''),
           slot=str(i.get('slot') or ''),pixel_hash=ph,png_hash=h)
    return put(root,r,raw)


def require_item_evidence(review,i,evidence):
    """A relative citation starts at the review directory, not the working directory."""
    if evidence:
        names=('pre',) if i['kind']=='cells' else ('grid','detail')
        try:
            proof=(review/evidence).resolve()
            sources={Path(i['files'][k]).resolve() for k in names if k in i['files']}
            if proof in sources and proof.is_file():
                if i['kind']=='cells' and sha(proof.read_bytes())!=i['frame']:
                    raise ValueError('Source frame changed.')
                return
        except (OSError,RuntimeError) as exc:
            raise ValueError('Cannot read the cited image.') from exc
    raise ValueError('Cite the saved image for this item.')


def current_rune_page(review, line, meta, questions):
    """Use the latest saved page answer for the sample, not just its review ID."""
    rows = sheet(review)
    if rows.get(line['id']) != line:
        raise ValueError('Rune answer does not match the saved page answer.')
    def stamp(row):
        when = datetime.fromisoformat(row.get('time') or '')
        if when.utcoffset() is None: raise ValueError('Missing page answer time offset.')
        return when
    sample, when = sample_key(meta), stamp(line)
    tied = False
    for key, other in rows.items():
        if key == line['id']: continue
        peer = item(review,key)
        if peer['kind'] != 'cells' or sample_key(peer) != sample: continue
        if not questions.recognition(key,peer):
            if questions.open_question(key,peer,other): continue   # work order 89: an unanswered free-text question is no newer answer
            return False
        if other.get('source') != 'user' or other.get('who') != 'user' or other.get('answer'): continue
        other_time = stamp(other)
        if other_time > when: return False
        tied |= other_time == when
    if tied: raise ValueError('Two review IDs for this sample have the same time. Save a fresh answer.')
    return True


def persist(review,line,root):
    import learn  # lazy: learn imports labelled
    if learn.is_held(line): return False  # an answer on hold (learn-hold.json) is never imported, also by `labelled.py save`
    i=item(review,line['id']); src=line.get('source') or ''
    manual=any(line.get(k) for k in ('label','source','evidence')); card=i['kind']=='portraits'; now=datetime.now(timezone.utc).isoformat()
    base=state=handling=name=''
    questions=QuestionIndex(review)
    if src in ('user-chat','page-answer') or line.get('answer') or not questions.recognition(line['id'],i): return False
    if manual and src=='user':
        if line.get('who')!='user' or not line.get('time') or not line.get('evidence'): raise ValueError('Missing user verification.')
        require_item_evidence(review,i,line['evidence'])
        now=line['time']; source='user-verified'; label=line['label']
        if card:
            base='portrait'
            if unknown_name(label): source=WITHDRAWN
            else: name=label
        else:
            base,state,handling=(line[k] for k in ('base','state','handling'))
            if label!=rune_label(base,state): raise ValueError('Inconsistent user annotation.')
            if not current_rune_page(review,line,i,questions): return False
            source=RUNE_PAGE
    elif manual and src=='outcome':
        from retrain import admission
        entry=admission(review,line)
        if not entry or entry[0]!='cells': raise ValueError('Outcome alone cannot verify a crop.')
        base,state=line['label'].split(':'); handling='unknown'; source='outcome-verified'
    elif not manual and card and trusted_detail(i):
        base,name,source='portrait',i['ocr'],'ocr-detail-verified'
    else: return False
    return publish_crop(root,i,review/'items'/line['id']/'crop.png',base=base,state=state,handling=handling,name=name,source=source,when=now)


def reviewed_passes(data):
    from rune_data import digest
    from build_portrait_dataset import detail_ocr,same_pass,screen
    root=data/'labelled'; n=0; reader=None
    for p in sorted((data/'portraits').glob('*/manifest.json')):
        for r in json.loads(p.read_bytes()):
            if not (r['gallery'] and not r.get('test_only') and r['name'] and r['source'] and r['ocr_name']==r['name']): continue
            if not same_pass(r['run'],r['grid'],r['detail']): continue
            # An old manifest has no detail hash. Read the title on the current evidence again.
            if reader is None: reader=screen.engine()
            dh,reading=detail_ocr(reader,Path(r['detail']),r['layout'])
            if r.get('ocr_detail_hash',dh)!=dh: raise ValueError('Portrait detail differs from the OCR evidence.')
            if reading['ocr_name']!=r['name']: continue
            i=dict(r,kind='portraits',files=dict(grid=r['grid'],detail=r['detail']),frame=digest(Path(r['grid'])),detail_hash=dh)
            n+=publish_crop(root,i,p.parent/r['crop'],base='portrait',state='',handling='',name=r['name'],source='ocr-detail-verified',when=datetime.now(timezone.utc).isoformat())
    return n


def training(root,kind,skip=()):
    import cv2
    import numpy as np
    from train_cell_classifier import features
    for r in catalogue(root).values():
        if r['pixel_hash'] in skip: continue  # conflicting answers for these pixels (learn.py): not a training label
        card=r['type']=='portrait'
        if card!=(kind=='portraits'): continue
        if not card and state_hold(r['state'],r['handling']): continue  # work order 86: a new state name that is no identifier, or has no known handling: held, the row stays in the catalogue
        raw=image(root,r); crop=cv2.imdecode(np.frombuffer(raw,np.uint8),cv2.IMREAD_COLOR)
        if crop is None or sha(crop.tobytes())!=r['pixel_hash']: raise ValueError('Invalid labelled pixels.')
        label=r['card_name'] if card else rune_label(r['type'],r['state'])
        # A state the benchmark does not know is yielded too: retrain.fit decides (user answers only, see rune_data.extended).
        yield kind,dict(sample=r['sample'],position=r['remarks'].split()[-1].rstrip('.'),run_hash=r['run_hash'],frame=r['frame'],detail_hash=r['detail_hash'],slot=r['slot'],crop_hash=r['pixel_hash'],
                        label=label,source=r['source'],evidence=r['crop']),features(crop)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('action',choices=('check','import-reviewed','save')); p.add_argument('--review',type=Path,default=REVIEW); p.add_argument('--id'); a=p.parse_args(); root=a.review.parent/'labelled'
    if a.action=='save':
        from review_queue import store; store(a.review)   # an eval or test run never writes the real store
        if not a.id: p.error('Use --id with save.')
        persist(a.review,sheet(a.review)[a.id],root)
    elif a.action=='import-reviewed': print('New verified portraits:',reviewed_passes(a.review.parent))
    else:
        if not (root/'labels.csv').is_file(): raise ValueError('Missing labelled CSV.')
        rows=catalogue(root,include_withdrawn=True); paths={r['crop'] for r in rows.values()}
        for r in rows.values(): image(root,r)
        actual={p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()}
        size=size_check(root)
        if actual!=paths|{'labels.csv'}: raise ValueError('Missing or unreferenced dataset file.')
        withdrawn=sum(r['source']==WITHDRAWN for r in rows.values())
        print(f'{len(rows)-withdrawn} labels, {withdrawn} withdrawals, {len(paths)} crops, {size:,} bytes.')
