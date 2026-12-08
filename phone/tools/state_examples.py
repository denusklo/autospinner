"""Rune-state examples and descriptions: ONE source for the review page (review_ui.py) and the pi ask_user form.

pick() chooses, for every rune state, the example image: a user-verified local example (the review item's crop or a
portable verified sample), else the saved example in fixtures/review-states, else none ("No example yet").
describe() gives title, hint and example file for each state (and writes the example PNGs to a folder for the pane
form); `python state_examples.py --review DIR --out DIR` prints that as JSON."""
import argparse
from datetime import datetime
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys

from PIL import Image

from labelled import catalogue, image as verified_image, require_item_evidence, sample_key, text
from review_queue import BASES, STATES, HANDLING, REVIEW, rune_label, sheet, state_names, item, ordered, QuestionIndex

ARCHIVED_EXAMPLES=Path(__file__).with_name('fixtures')/'review-states'
STATE_HINTS={
    'normal':'Plain color symbol. Use the ordinary match rule unless the current skill names this color or position.',
    'enhanced':'Bright rune with a highlighted symbol. Read the shield text for an enhanced-rune requirement.',
    'frozen':'Ice covers the rune. Under skill 491 a survivor cannot match for three turns. Older labels also used Frozen for first-turn ice.',
    'fogged':'Gray fog hides the color. Read the fog skill before you select a route. Do not guess the base.',
    'shocked':'Electric light crosses the rune. Read 電擊 for the contact restriction and the required clear.',
    'locked':'The rune has a lock shimmer. Skill 1750 permits matches but reduces attack for each lock cleared.',
    'weathered':'A white mark crosses the center. Read the weathering skill for the effect of contact.',
    'bubble':'A translucent sphere covers the rune. Under skill 6951, clear a direct neighbor of each bubble.',
    'shattered':'Cracks cross a dark, broken cell. The 碎裂 rule excludes that position from the route and matches.',
    'briar':'A dark rose or thorn ring covers the tile. You can cross it and match there, but must not end the drag there.',
    'thorn':'A black thorn fence marks a sealed column. Runes can move through the column but cannot match inside it.',
    'shield':'A pale shield rim covers the rune. The shield travels with it. Read the skill for how many shields must remain.',
    'curse':'A pink flower badge sits in the top-right corner. It travels with the rune. Avoid clearing that rune.',
    'iced':'New ice crystals cover a rune that can still match. Under skill 491, clear it on this turn before it freezes.',
    'hurricane':'A gray cyclone hides a column. Its cells cannot match, start a drag, or form part of a route.',
    'burning':'A fire trail marks cells touched during the drag. Read the skill for how long each position burns.',
    'edge_no_clear':'Flames cover a fixed position. Avoid dissolving its rune, even in a cascade. This hazard is not limited to edge columns.',
    'no_solvable':'A prohibition ring and slash cover a rune. Read the skill to identify the color that must not dissolve.',
    'hidden':'A question mark or gray substitute symbol hides the color. Do not guess the base from that symbol.',
    'disguised':'The rune looks like another color. Select this only if separate evidence confirms the disguise.',
    'elf_mark':'An Elf race emblem marks the rune. The emblem alone does not mean that the rune is enhanced.',
    'disaster_mark':'A purple skull marks Pandora’s 災害 position. It does not change the rune color or cancel another effect.',
    'go':'A GO marker identifies the required starting tile. Read the start and end conditions for this wave.',
    'end':'The end marker identifies an allowed release tile. It is not the GO marker.',
    'puzzle_outline':'A border or dotted line marks the puzzle shape. Read the shield text for the required color and shape.',
    'new':'A visible mark is not on this list. Name it and read its skill text, or choose Unknown for handling.',
}


STATE_TITLES={'thorn':'Thorn (sealed column)','shocked':'Shocked (electric)','edge_no_clear':'Fiery no-clear position',
              'no_solvable':'No-solvable color ring','hidden':'Hidden (question mark)','disaster_mark':'Pandora mark (災害)',
              'go':'GO (start)','end':'End marker'}


def local_crop(review,key,meta):
    raw=(review/'items'/key/'crop.png').read_bytes()
    size=180 if meta['kind']=='cells' else 116
    try:
        with Image.open(BytesIO(raw),formats=['PNG']) as im:
            if im.size!=(size,size) or im.mode!='RGB' or im.is_animated:
                raise ValueError('Unexpected review crop format.')
            if sha256(im.tobytes('raw','BGR')).hexdigest()!=meta['crop_hash']:
                raise ValueError('Review crop pixels changed.')
    except Image.DecompressionBombError as exc:
        raise ValueError('Unexpected review crop size.') from exc
    return raw  # Serve the bytes that passed the pixel check, not a second file read.


def example_candidates(review,verified,queue,saved,issues):
    versions={}
    def add(sample,user,when,key,base,state,handling):
        stamp=datetime.fromisoformat(when)
        if stamp.utcoffset() is None: raise ValueError('Missing verification time offset.')
        versions.setdefault(sample,{}).setdefault((user,stamp),[]).append((key,base,state,handling))
    for sample,r in verified.items():
        if r['type']!='portrait':
            add(sample,r['verified_by']=='user',r['time'],'',r['type'],r['state'],r['handling'])
    for key,meta in queue:
        r=saved[key]
        if meta['kind']!='cells' or r.get('source')!='user': continue
        try:
            state=r.get('state') or ''; base=r.get('base'); handling=r.get('handling')
            require_item_evidence(review,meta,r.get('evidence'))
            if (r.get('who')!='user' or base not in BASES
                    or handling not in HANDLING or r.get('label')!=rune_label(base,state)):
                raise ValueError('Incomplete or inconsistent user answer.')
            for name in state_names(state): text(name,80)
            add(sample_key(meta),True,r.get('time') or '',key,base,state,handling)
        except ValueError: issues.add(key)

    # Pick one verification per sample before assigning that sample to any state.
    candidates=[]
    for sample,answers in versions.items():
        rank=max(answers); latest=answers[rank]
        if len({(b,frozenset(state_names(s)),h) for _,b,s,h in latest})!=1:
            issues.update(key or sample for key,_,_,_ in latest)
            continue  # No winner for conflicting answers at the same instant.
        for key,_,state,_ in latest:
            candidates.append((';' in state,not rank[0],bool(key),sample,key,state))
    # Prefer single-state examples, user answers, and portable copies of equal answers.
    return [(sample,key,state) for _,_,_,sample,key,state in sorted(candidates)]


def pick(review,verified,queue,saved):
    """-> ({state: (kind, ref, caption)}, issues). kind 'local' (ref = review item key), 'verified' (ref = sample)
    or 'archive' (ref = state). A state without an example is absent."""
    issues=set(); examples={}; items=dict(queue)
    def offer(state,kind,ref,caption,frame):
        for name in state_names(state):
            # This documented skill-491 frame shows the first turn, before the ice hardens.
            # Its original user labels say 'frozen'. Change only which example is displayed.
            if name=='frozen' and frame=='22cb1e39d8e396ff2390fe15b805104435432f69f046b5c920996b67b7c8438b':
                examples.setdefault('iced',(kind,ref,'First turn of skill 491 (legacy Frozen label)'))
            else: examples.setdefault(name if name in STATES else 'new',(kind,ref,caption))
    for sample,key,state in example_candidates(review,verified,queue,saved,issues):
        try:
            if key:
                local_crop(review,key,items[key]); offer(state,'local',key,'Local user example: '+state,items[key]['frame'])
            else:
                row=verified[sample]; verified_image(review.parent/'labelled',row)
                offer(state,'verified',sample,'Verified: '+state,row['frame'])
        except (OSError,ValueError): issues.add(key or sample)
    for state in STATES:
        if state not in examples and state!='new' and (ARCHIVED_EXAMPLES/(state+'.png')).is_file():
            examples[state]=('archive',state,'Saved example: '+state)
    return examples,issues


def example_url(kind,ref):
    return {'local':f'/image/{ref}/crop','verified':'/example/verified/'+ref,'archive':'/example/archive/'+ref}[kind]


def example_file_bytes(review,kind,ref,verified):
    if kind=='local': return local_crop(review,ref,item(review,ref))
    if kind=='verified': return verified_image(review.parent/'labelled',verified[ref])
    return (ARCHIVED_EXAMPLES/(ref+'.png')).read_bytes()


def describe(review=REVIEW,out=None):
    """{state: dict(title, hint, caption, image)} for every state; image is a PNG file in `out` or None."""
    review=Path(review); verified=catalogue(review.parent/'labelled'); saved=sheet(review)
    try:
        index=QuestionIndex(review); queue=[(k,m) for k,m in ordered(review,saved) if not index.prompt(k,m)]   # like the review page
        examples,issues=pick(review,verified,queue,saved)
    except (OSError,ValueError): examples,issues={},set()
    out=Path(out) if out else None
    if out: out.mkdir(parents=True,exist_ok=True)
    result={}
    for state in STATES:
        kind,ref,caption=examples.get(state,(None,None,''))
        image=None
        if kind and out:
            try:
                path=out/(state+'.png'); path.write_bytes(example_file_bytes(review,kind,ref,verified)); image=str(path)
            except (OSError,ValueError,KeyError): caption=''
        result[state]=dict(title=STATE_TITLES.get(state,state.replace('_',' ').capitalize()),hint=STATE_HINTS[state],
                           caption=caption if image else 'No example yet',image=image)
    return result


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--review',type=Path,default=REVIEW); p.add_argument('--out',type=Path)
    a=p.parse_args(argv); print(json.dumps(describe(a.review,a.out),ensure_ascii=False)); return 0


if __name__=='__main__':
    for stream in (sys.stdout,sys.stderr):
        if hasattr(stream,'reconfigure'): stream.reconfigure(encoding='utf-8')
    sys.exit(main())
