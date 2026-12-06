"""Local review records. Only this module writes the human label sheet."""
import csv
from datetime import datetime,timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import tempfile

REPO=Path(__file__).resolve().parents[2]
REVIEW=REPO/'phone/datasets/review'
FIELDS=('id','label','source','evidence','who','time','base','state','handling','remarks')
BASES=('water','fire','wood','light','dark','heart','unknown')
# CSV identifiers. Keep existing spellings and the custom-name option last.
STATES=('normal','enhanced','frozen','fogged','shocked','locked','weathered','bubble','shattered',
        'briar','thorn','shield','curse','iced','hurricane','burning','edge_no_clear','no_solvable',
        'hidden','disguised','elf_mark','disaster_mark','go','end','puzzle_outline','new')
ORDINARY='normal (no special rule)'
HANDLING=(ORDINARY,'clear only if useful','must clear','must not clear','do not touch','unknown')


def state_names(value):
    """Read one legacy state or a semicolon-separated list from either CSV."""
    names=value.split(';')
    if (len(names)>len(STATES) or len(set(names))!=len(names) or
            any(not n or len(n)>80 or not n.isprintable() or n.strip()!=n for n in names)):
        raise ValueError('Use one or more distinct rune states.')
    return names


def rune_label(base,state):
    variants=('fog_unknown' if n=='fogged' else n for n in state_names(state))
    return base+':'+';'.join(variants)


def selected_states(choices,new_state):
    # The HTTP form sends a repeated field. Existing callers can still pass one choice.
    if isinstance(choices,str): choices=[choices]
    if (not choices or any(c not in STATES for c in choices) or len(set(choices))!=len(choices)):
        raise ValueError('Select at least one rune state. Select each state only once.')
    if 'new' in choices:
        new_state=new_state.strip()
        if not new_state or ';' in new_state or new_state in STATES:
            raise ValueError('Give the new state a distinct name without a semicolon.')
    state=';'.join(new_state if c=='new' else c for c in STATES if c in choices)
    state_names(state)
    return state


def item(review,key):
    if not re.fullmatch('[0-9a-f]{64}',key): raise ValueError('Invalid item ID.')
    raw=(review/'items'/key/'item.json').read_bytes()
    if sha256(raw).hexdigest()!=key: raise ValueError('Item evidence changed.')
    return json.loads(raw)


def sheet(review):
    path=review/'labels.csv'
    if not path.exists(): return {}
    with path.open(encoding='utf-8-sig',newline='') as f:
        rd=csv.DictReader(f)
        if not rd.fieldnames or not set(FIELDS[:4])<=set(rd.fieldnames) or set(rd.fieldnames)-set(FIELDS): raise ValueError('Unexpected label sheet columns.')
        rows={}
        for r in rd:
            if not re.fullmatch('[0-9a-f]{64}',r['id']) or r['id'] in rows or None in r: raise ValueError('Invalid or duplicate label row.')
            rows[r['id']]=r
        return rows


def change(review, update):
    review.mkdir(parents=True,exist_ok=True); lock=review/'labels.lock'
    with lock.open('x'): pass
    try:
        rows=sheet(review); result=update(rows)
        with tempfile.NamedTemporaryFile(mode='w',dir=review,encoding='utf-8',newline='',delete=False) as tmp:
            w=csv.DictWriter(tmp,fieldnames=FIELDS); w.writeheader(); w.writerows(rows.values())
        os.replace(tmp.name,review/'labels.csv'); return result
    finally: lock.unlink()


def register(review,ids):
    def add(rows):
        fresh=sorted(set(ids)-rows.keys()); rows.update({k:{'id':k} for k in fresh}); return len(fresh)
    return change(review,add)


def human_label(review,key,form,source='user'):
    r=item(review,key); base=state=handling=''; remarks=form.get('remarks','').strip()
    if len(remarks)>1500: raise ValueError('Keep remarks under 1,500 characters.')
    if source not in ('user','user-chat') or (source=='user-chat' and not remarks): raise ValueError('Record the user answer and its source.')
    if r['kind']=='portraits':
        label=form.get('name','').strip()
        if not label or len(label)>160: raise ValueError('Enter a card name or unknown.')
    else:
        base=form.get('base',''); handling=form.get('handling','')
        if base not in BASES or handling not in HANDLING: raise ValueError('Choose a rune type and a handling rule.')
        state=selected_states(form.get('state'),form.get('new_state',''))
        label=rune_label(base,state)
    image=r['files']['grid' if r['kind']=='portraits' else 'pre']
    answer=dict(id=key,label=label,source=source,evidence=image,who='user',time=datetime.now(timezone.utc).isoformat(),
                base=base,state=state,handling=handling,remarks=remarks)
    def replace(rows):
        if key not in rows: raise ValueError('This item is not in the queue.')
        rows[key]=answer
    change(review,replace); return answer


def ordered(review):
    # Keep the order stable across Save and Back. Questions come first.
    pairs=[(k,item(review,k)) for k in sheet(review)]
    return sorted(pairs,key=lambda p:('ask-user' not in p[1]['flags'],p[1]['run'],p[1].get('row',0),p[1].get('col',0),p[0]))
