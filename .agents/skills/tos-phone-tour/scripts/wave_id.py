"""Record a verified local PNG or identify its wave. No device commands."""
import argparse
import helptext
import hashlib
import json
from pathlib import Path
import re
import tempfile
import unicodedata

import cv2
import numpy as np

from ocr import CONVERTER
import screen
import stage_plan

ART = np.s_[290:410,185:365]
BANNER = np.s_[249:330,44:505]


def digest(data): return hashlib.sha256(data).hexdigest()


def fingerprint(im): return digest(im.tobytes())


def scene(im): return digest(im[:620].tobytes()+im[1070:].tobytes())


def context(stage,n):
    w=stage['waves'][n-1]
    fields=[stage[k] for k in ('id','kind','name','path','team','helper')]+[len(stage['waves']),n,w['enemies'],w['skills']]
    return digest(json.dumps(fields,sort_keys=True,ensure_ascii=False).encode('utf-8'))


def native(path):
    with path.open('rb') as f:
        if f.read(8)!=b'\x89PNG\r\n\x1a\n': raise ValueError('Use a lossless PNG.')
    im=screen.read_frame(path)
    if im.shape==(2340,1080,3): return cv2.resize(im,(540,1170),interpolation=cv2.INTER_AREA)
    if im.shape!=(1170,540,3): raise ValueError('Expected a complete 540x1170 or 1080x2340 capture.')
    return im


def observations(rows):
    """Full-screen OCR has 1080x2340 coordinates. Keep name and counter regions disjoint from the art."""
    counters=[]; names=[]
    for text,score,x,y in rows:
        caption=88<=x<=1010 and 498<=y<=660
        fraction=any(c in unicodedata.normalize('NFKC',text) for c in '/⁄∕')
        if 'battle' in text.casefold() or (caption and fraction):
            m=re.fullmatch(r'Battle\s*(\d{2})\s*/\s*(\d{2})',text.strip(),re.I|re.ASCII)
            counters.append(tuple(map(int,m.groups())) if m and score>=.93 and 430<=x<=680 and 510<=y<=650 else None)
        if 80<=x<=1000 and 250<=y<=425:
            names.append(compact(text) if score>=.93 else None)  # Keep unreadable header boxes as vetoes.
    return {'wave_counters':counters,'wave_names':names}


def compact(text):
    text=unicodedata.normalize('NFKC',text).replace('‧','·')
    return CONVERTER.convert(''.join(text.split()))  # Script and separator variants only, not fuzzy OCR.


def counter(data,total):
    seen=data.get('wave_counters',[])
    if len(seen)!=1 or seen[0] is None: return None
    n,limit=seen[0]; return n if limit==total and 1<=n<=total else None


def skill_keys(w):
    return {str(s['id']) if s['id'] is not None else s.get('requirement') for s in w['skills']}-{None}


def badge(im,x): return im[250:281,x:x+26]


def require_detail(file,im):
    if file in ('enemy.png','badge.png'):
        lo,hi=np.percentile(cv2.cvtColor(im,cv2.COLOR_BGR2GRAY),[10,90])
        if hi-lo<24: raise ValueError(f'Insufficient visible detail: {file}')


def save_crop(folder,file,im):
    require_detail(file,im)
    if not cv2.imwrite(str(folder/file),im): raise ValueError('Cannot write wave crop.')
    return fingerprint(im)


def library_path(plan,stage): return plan.parent/stage['id']/'refs'


def record(plan,stage,n,im,*,skill=None,x=None,banner=None,hp=None):
    if not 1<=n<=len(stage['waves']): raise ValueError('Wave is outside the plan.')
    if (skill is None)!=(x is None): raise ValueError('Give both the verified badge position and its skill.')
    if skill is not None and (not 0<=x<=514 or [i for i,w in enumerate(stage['waves'],1) if skill in skill_keys(w)]!=[n]):
        raise ValueError('The badge must identify a distinct declared skill of this wave.')
    root=library_path(plan,stage); root.mkdir(parents=True,exist_ok=True); dest=root/f'w{n}'
    if dest.exists(): raise ValueError('Reference already exists. Inspect it instead of replacing it.')
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        out=Path(tmp)/'wave'; out.mkdir()
        meta=dict(context=context(stage,n),scene=scene(im),art=save_crop(out,'enemy.png',im[ART]))
        if skill is not None: meta.update(skill=skill,x=x,badge=save_crop(out,'badge.png',badge(im,x)))
        if hp is not None:
            if not re.fullmatch(r'[0-9]{1,8}/[1-9][0-9]{0,7}',hp) or int(hp.split('/')[0])>int(hp.split('/')[1]): raise ValueError('Invalid verified HP.')
            meta.update(hp=hp,strip=save_crop(out,'hp.png',im[596:620]))
        if banner is not None: meta.update(banner=fingerprint(banner),caption=save_crop(out,'counter.png',banner[BANNER]))
        (out/'reference.json').write_text(json.dumps(meta,indent=2)+'\n',encoding='utf-8'); out.rename(dest)
    return dest


class Library:
    def __init__(self,plan,stage):
        self.stage=stage; self.rows={}
        for n in range(1,len(stage['waves'])+1):
            folder=library_path(plan,stage)/f'w{n}'
            if not folder.exists(): continue
            m=json.loads((folder/'reference.json').read_bytes())
            if m['context']!=context(stage,n): continue  # A changed encounter needs new verification.
            keys=set(m); badge_keys={'x','badge','skill'}; counter_keys={'caption','banner'}
            required={'art','scene','context'} | (badge_keys if keys & badge_keys else set()) | (counter_keys if keys & counter_keys else set())
            if keys & {'hp','strip'}: required |= {'hp','strip'}
            if keys!=required or any(not isinstance(m[k],str) or not re.fullmatch('[a-f0-9]{64}',m[k]) for k in keys-{'x','skill','hp'}):
                raise ValueError(f'Invalid wave reference: {folder.name}')
            if 'badge' in m and (type(m['x']) is not int or not 0<=m['x']<=514 or m['skill'] not in skill_keys(stage['waves'][n-1])):
                raise ValueError('Invalid badge reference.')
            if 'hp' in m and not re.fullmatch('[0-9]{1,8}/[1-9][0-9]{0,7}',m['hp']): raise ValueError('Invalid HP record.')
            for k,file,size in [('art','enemy.png',(120,180)),('strip','hp.png',(24,540)),('badge','badge.png',(31,26)),('caption','counter.png',(81,461))]:
                if k=='art' or k in m:
                    im=screen.read_frame(folder/file)
                    if im.shape[:2]!=size or fingerprint(im)!=m[k]: raise ValueError(f'Changed wave crop: {folder.name}/{file}')
                    require_detail(file,im)
            self.rows[n]=m

    def entry_hp(self,n,ref,before,old,frame,new):
        a=self.rows.get(n,{}); b=self.rows.get(n+1,{})
        if ('hp' not in a or 'hp' not in b or tuple(old)!=tuple(new) or a['scene']!=scene(ref)
                or b['scene']!=scene(frame)): return False
        return all(r['strip']==fingerprint(strip) and r['hp']==f'{hp[0]}/{hp[1]}'
                   for r,strip,hp in ((a,before,old),(b,frame[596:620],new)))

    def identify(self,im,data,previous_counter=None):
        """A disagreement is a veto. A reference filename or a second copy of the same image never votes."""
        total=len(self.stage['waves']); signals={}
        if data.get('transition') or data.get('wave_counters'):
            n=counter(data,total)
            if n is None: return None,{'refusal':'unreadable_wave_counter'}
            signals['counter']=n
        if previous_counter is not None: signals['observed_counter']=previous_counter
        waves=self.stage['waves']; names=data.get('wave_names',[]); name_hits=set(); badge_hits=set()
        if names:
            if not all(names) or len(names)!=len(set(names)): return None,{'refusal':'unresolved_enemy_header'}
            for key in names:
                if len({raw for w in waves for raw in w['enemies'] if compact(raw)==key})>1:
                    return None,{'refusal':'ambiguous_enemy_name'}
            name_hits={w['wave'] for w in waves if sorted(map(compact,w['enemies']))==sorted(names)}
            if not name_hits: return None,{'refusal':'unresolved_enemy_header'}
        art=fingerprint(im[ART]); arts={n for n,r in self.rows.items() if r['art']==art}
        for n,w in enumerate(waves,1):
            r=self.rows.get(n,{})
            if 'badge' in r and fingerprint(badge(im,r['x']))==r['badge']:
                if (sum(r['skill'] in skill_keys(v) for v in self.stage['waves'])!=1 or
                        sum(v.get('badge')==r['badge'] for v in self.rows.values())!=1): return None,{'refusal':'ambiguous_skill'}
                badge_hits.add(n)
        for key,hits in [('enemy_art',arts),('enemy_name',name_hits),('skill_badge',badge_hits)]:
            if len(hits)>1: return None,{'refusal':'ambiguous_'+key}
            if hits: signals[key]=next(iter(hits))
        votes=set(signals.values())
        if len(votes)>1: return None,{**signals,'refusal':'conflicting_wave_evidence'}
        if 'counter' in signals or 'observed_counter' in signals: return votes.pop(),signals
        if len(signals)>=2:
            n=votes.pop(); lineup=set(map(compact,self.stage['waves'][n-1]['enemies']))
            if (any(not w['enemies'] or not skill_keys(w) for w in waves)
                    or any(lineup.intersection(map(compact,w['enemies'])) for w in waves if w['wave']!=n)):
                return None,signals  # Not enough to distinguish these encounters without a counter.
            return n,signals
        return None,signals


def main():
    from types import SimpleNamespace
    import turn
    p=argparse.ArgumentParser(epilog=helptext.text('plan'), formatter_class=argparse.RawDescriptionHelpFormatter, description=__doc__); p.add_argument('action',choices=['record','identify']); p.add_argument('plan',type=Path); p.add_argument('frame',type=Path)
    p.add_argument('--wave',type=int); p.add_argument('--verified',action='store_true'); p.add_argument('--badge-x',type=int); p.add_argument('--skill'); p.add_argument('--banner',type=Path); p.add_argument('--hp',help='Visually verified CURRENT/MAX on the complete strip.')
    a=p.parse_args(); stage=stage_plan.load(a.plan); im=native(a.frame); reader=screen.engine(); data=turn.scan(im,reader)
    guards=SimpleNamespace(stop_cd=None,min_hp_percent=0)
    def battle(hud):
        try: return turn.hud_state(hud,guards)=='battle'
        except turn.Stop as e: raise ValueError(str(e)) from e
    if a.action=='identify':
        if not battle(dict(data,transition=False)): raise ValueError('Not a battle HUD.')
        n,signals=Library(a.plan,stage).identify(im,data); print(json.dumps(dict(wave=n,signals=signals,identification_only=True))); return 0 if n else 2
    if not a.verified or a.wave is None: p.error('Confirm the stage, difficulty, wave, and visible artwork with --verified --wave N.')
    if not battle(data): p.error('Expected a settled battle reference.')
    # Do not record a preview, dim board, or enemy-free animation as a resting scene.
    if not data['enemy_cd']: p.error('The reference needs a readable enemy CD.')
    banner=native(a.banner) if a.banner else None
    if banner is not None:
        hud=turn.scan(banner,reader)
        if counter(hud,len(stage['waves']))!=a.wave or not battle(dict(hud,transition=False)): p.error('Banner does not confirm the selected wave.')
    if a.hp and a.hp!=f"{data['hp'][0]}/{data['hp'][1]}": p.error('The verified HP differs from the screen reading.')
    print(record(a.plan,stage,a.wave,im,skill=a.skill,x=a.badge_x,banner=banner,hp=a.hp)); return 0


if __name__=='__main__':
    try: raise SystemExit(main())
    except (ValueError,OSError,KeyError) as e: raise SystemExit(str(e))
