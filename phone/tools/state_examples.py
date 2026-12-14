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
from review_queue import BASES, STATES, HANDLING, REVIEW, rune_label, sheet, state_hold, state_names, item, ordered, QuestionIndex

ARCHIVED_EXAMPLES=Path(__file__).with_name('fixtures')/'review-states'
# No example until a real question-mark crop is verified by the user (work order 50): hidden.png was a grey rune
# with a visible symbol, which is a black-and-white rune (monochrome). Neither labelled data nor the archive may offer one.
NO_EXAMPLE=frozenset({'hidden'})
LEGACY_EXAMPLE={'elf_mark':'race_mark','shield':'blessed'}   # an old elf_mark example shows under race_mark; an old shield example under blessed (work order 74: one state)
# User answers of 2026-12-09 about the saved pictures: they replace the generic caption of an ARCHIVE example only.
EXAMPLE_NOTES={'hurricane':'example also carries thorn',
               'briar':'the dark faded ring is briar; the corner mark is a race rune',
               'race_mark':'Saved example: elf mark (妖精類)'}
STATE_HINTS={
    'normal':'Plain color symbol. Use the ordinary match rule unless the current skill names this color or position.',
    'enhanced':'Bright rune with a highlighted symbol. Read the shield text for an enhanced-rune requirement.',
    'frozen':'Frozen (冰封): ice shards cover the whole rune (3 levels, each with its own shape and colour; the level drops by one every turn). A frozen rune CANNOT be dissolved before it has thawed (3 turns from level 3), but it CAN be moved (user, 2026-12-12). It blocks a line: a frozen rune inside a line of three of one colour does not make the other two dissolve. Handling: choose "may be moved, does not dissolve". Optional: choose the level. Iced is a different state: an iced rune CAN be dissolved. Under skill 491 a survivor cannot match for three turns.',
    'fogged':'Gray fog hides the color. Read the fog skill before you select a route. Do not guess the base.',
    'shocked':'Electric light crosses the rune. Read 電擊 for the contact restriction and the required clear.',
    'locked':'The rune has a lock shimmer. Skill 1750 permits matches but reduces attack for each lock cleared.',
    'weathered':'A white mark crosses the center. Read the weathering skill for the effect of contact.',
    'bubble':'A translucent sphere covers the rune. Under skill 6951, clear a direct neighbor of each bubble.',
    'shattered':'Cracks cross a dark, broken cell. The 碎裂 rule excludes that position from the route and matches.',
    'briar':'The mark of briar is the dark faded ring. You can cross it and match there, but must not end the drag there. A mark in the corner is a different attribute (a race rune).',
    'thorn':'A black thorn fence marks a sealed column. Runes can move through the column but cannot match inside it.',
    'shield':'Old label. It reads as Glass shield (加護), the state blessed: the two old pictures shield and blessed are ONE state (user, 2026-12-12: "the 2 shield are the same"). New answers use Glass shield.',
    'curse':'A pink flower badge sits in the top-right corner. It travels with the rune. Avoid clearing that rune.',
    'iced':'Iced (凍結): white ice crystals cover the lower two thirds of a rune, its top is still visible (user, 2026-12-12, shown the picture of six iced Light runes: "this look is 凍結 = your iced (can still dissolve); 冰封 is frozen", answer "correct"). An iced rune CAN be dissolved like any rune and plays as its base colour. At the end of the turn an iced rune that was not dissolved becomes frozen (冰封), so clearing iced runes this turn is usually wanted (a note, not a rule). Frozen is a different state: a frozen rune is covered by the full crystal and cannot be dissolved. Handling: normal, clear only if useful or must clear.',
    'hurricane':'A gray cyclone hides a column. Its cells cannot match, start a drag, or form part of a route. States can stack: tick every state the rune shows (the saved example also carries thorn).',
    'burning':'A fire trail marks cells touched during the drag. Read the skill for how long each position burns.',
    'edge_no_clear':'Flames cover a fixed position. Avoid dissolving its rune, even in a cascade. This hazard is not limited to edge columns.',
    'no_solvable':'A prohibition ring and slash cover a rune. Read the skill to identify the color that must not dissolve.',
    'hidden':'A question mark replaces the rune. The type cannot be known: answer type unknown. A route may only guess.',
    'monochrome':'The color is gone (black and white) but the symbol is still visible. Read the rune type from the symbol.',
    'disguised':'The rune looks like another color. Select this only if separate evidence confirms the disguise.',
    'elf_mark':'Old label. It reads as Race rune (種族符石) with race 妖精類; new answers use Race rune. The emblem alone does not mean that the rune is enhanced.',
    'race_mark':'A race rune (種族符石): a race emblem in the corner of the rune. Every race has its own emblem; we only have an example of the elf mark (妖精類). The emblem alone does not mean that the rune is enhanced. Optional: choose the race.',
    'disaster_mark':'A purple skull marks Pandora’s 災害 position. It does not change the rune color or cancel another effect.',
    'go':'A GO marker identifies the required starting tile. Read the start and end conditions for this wave.',
    'end':'The end marker identifies an allowed release tile. It is not the GO marker.',
    'puzzle_outline':'A border or dotted line marks the puzzle shape. Tick this for a cell inside the outlined shape; the shape is read from the whole board. A puzzle is not about one rune: the outline spans several cells. Read the shield text for the required color and shape.',
    'sticky':'A bright glow pulses on the rune and speckles drift around it. When a drag touches it, the move stops there (user answer, 2026-12-10). Never route through it; handling: do not touch. A route may only end on it when the solver says so.',
    'blessed':'Glass shield (加護): a glass shield with a pale rim covers the rune (seen after the Pandora active). It is ONE state (user, 2026-12-12: "the 2 shield are the same"). The rune plays as its base colour (read the colour under the shield) and it is definitely resolvable when matched in three (user: "it is definitely resolvable when match with 3"). Whether the plan should resolve it depends on the enemy skill (user: "some times it depends on the enemy skill on the result of the rune decision"): resolve all of them, resolve some but keep at least one, or resolve none. The skill of the wave decides, not this state: choose the handling normal.',
    'shot':'A beam crosses a whole row and washes out the colours of its runes. A touch on a cell of that row stops the move, like sticky. Tick it for the cells of the beam row; a route must not pass through the row.',
    'position':'Position brackets (指定位置): yellow corner brackets sit around a cell (user, 2026-12-12, shown the picture: "the brackets mark those specified positions [of the skill 符石轉光] and are only information; the runes inside play normally", answer "correct"). Tick it for the cell inside the brackets and name the rune type as usual; the rune plays as its colour, nothing else changes. Skill 符石轉光: at the end of the turn every rune of the same kind as the runes at the marked positions becomes Light. Handling: normal.',
    'new':'A visible mark is not on this list. Name it and read its skill text, or choose Unknown for handling.',
}


STATE_TITLES={'thorn':'Thorn (sealed column)','shocked':'Shocked (electric)','edge_no_clear':'Fiery no-clear position',
              'no_solvable':'No-solvable color ring','hidden':'Hidden (question mark)','monochrome':'Black and white (黑白符石)','disaster_mark':'Pandora mark (災害)',
              'go':'GO (start)','end':'End marker','sticky':'Sticky (touch stops the move)','blessed':'Glass shield (加護)','shield':'Shield (old label: glass shield 加護)','shot':'Shot row (beam, touch stops the move)','position':'Position bracket (指定位置)','iced':'Iced (凍結, can dissolve)','frozen':'Frozen (冰封, cannot dissolve)','race_mark':'Race rune (種族符石)','elf_mark':'Elf mark (old label: race rune 妖精類)'}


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
        if r['type']!='portrait' and not state_hold(r['state'],r['handling']):   # work order 86: a held state is never offered as an example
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
            if state_hold(state,handling): continue   # work order 86: stored, but never an example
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


def archive_pixels(state):
    """sha256 of the pixels (BGR bytes, like the crop hash of a review item) of the saved example of STATE."""
    import cv2
    im=cv2.imread(str(ARCHIVED_EXAMPLES/(state+'.png')))
    return sha256(im.tobytes()).hexdigest() if im is not None else ''


def pick(review,verified,queue,saved,exclude=()):
    """-> ({state: (kind, ref, caption)}, issues). kind 'local' (ref = review item key), 'verified' (ref = sample)
    or 'archive' (ref = state). A state without an example is absent. EXCLUDE: pixel hashes whose pictures are not offered (also not the archive's)."""
    issues=set(); examples={}; items=dict(queue)
    def offer(state,kind,ref,caption,frame):
        for name in state_names(state):
            if name in NO_EXAMPLE: continue
            name=LEGACY_EXAMPLE.get(name,name)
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
        if state not in examples and state!='new' and state not in NO_EXAMPLE and (ARCHIVED_EXAMPLES/(state+'.png')).is_file() and not (exclude and archive_pixels(state) in exclude):
            examples[state]=('archive',state,EXAMPLE_NOTES.get(state,'Saved example: '+state))
    return examples,issues


def example_url(kind,ref):
    return {'local':f'/image/{ref}/crop','verified':'/example/verified/'+ref,'archive':'/example/archive/'+ref}[kind]


def example_file_bytes(review,kind,ref,verified):
    if kind=='local': return local_crop(review,ref,item(review,ref))
    if kind=='verified': return verified_image(review.parent/'labelled',verified[ref])
    return (ARCHIVED_EXAMPLES/(ref+'.png')).read_bytes()


def describe(review=REVIEW,out=None,exclude=()):
    """{state: dict(title, hint, caption, image)} for every state; image is a PNG file in `out` or None.
    EXCLUDE (work order 76): pixel hashes (crop hashes) whose crops are never offered as an example, so a judge that looks at a crop
    is not shown that very crop with its answer (the leave-one-out sheet of the judge benchmark)."""
    review=Path(review); verified=catalogue(review.parent/'labelled'); saved=sheet(review)
    exclude=frozenset(exclude)
    if exclude: verified={k:r for k,r in verified.items() if r['pixel_hash'] not in exclude}
    try:
        index=QuestionIndex(review); queue=[(k,m) for k,m in ordered(review,saved) if not index.prompt(k,m) and m.get('crop_hash') not in exclude]   # like the review page
        examples,issues=pick(review,verified,queue,saved,exclude)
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


TYPE_TITLES={'water':'Water (水)','fire':'Fire (火)','wood':'Wood (木)','light':'Light (光)','dark':'Dark (暗)','heart':'Heart (心)'}


def type_examples(review=REVIEW,out=None,exclude=()):
    """{base: PNG file in `out` or None} for the six rune types: a user-verified plain ('normal') crop from the labelled
    data, the earliest user-verified one of each type (one source, no copied files in the repository). EXCLUDE: pixel hashes never used."""
    review=Path(review); root=review.parent/'labelled'; result={b:None for b in TYPE_TITLES}; exclude=frozenset(exclude)
    try: rows=catalogue(root)
    except (OSError,ValueError): return result
    out=Path(out) if out else None
    if out: out.mkdir(parents=True,exist_ok=True)
    for base in TYPE_TITLES:
        pool=sorted(((r['verified_by']!='user',r['time'],r['sample'],r) for r in rows.values()
                    if r['type']==base and r['state']=='normal' and r['handling']==HANDLING[0] and r['pixel_hash'] not in exclude),key=lambda t:t[:3])
        for *_,row in pool:
            try:
                raw=verified_image(root,row)
                if out: path=out/('type-'+base+'.png'); path.write_bytes(raw); result[base]=str(path)
                break
            except (OSError,ValueError): continue
    return result


def _font(size):
    from PIL import ImageFont
    for name in ('msjh.ttc','msyh.ttc','NotoSansCJK-Regular.ttc','arial.ttf','DejaVuSans.ttf'):
        try: return ImageFont.truetype(name,size)
        except OSError: continue
    return ImageFont.load_default()


def contact_sheet(sections,path,columns=6,tile=108):
    """One PNG: `sections` = [(heading, [(title, png file or None)])]. Every picture has its name below it;
    an entry without a picture says 'no example yet'. Returns the path."""
    from PIL import ImageDraw
    big,small=_font(20),_font(13); cw,ch=tile+28,tile+58
    rows=sum(-(-len(items)//columns) for _,items in sections)
    sheet=Image.new('RGB',(columns*cw+20,rows*ch+len(sections)*40+20),(24,26,32)); draw=ImageDraw.Draw(sheet); y=14
    for heading,items in sections:
        draw.text((10,y),heading,font=big,fill=(240,200,90)); y+=36
        for n,(title,file) in enumerate(items):
            x=10+(n%columns)*cw; top=y+(n//columns)*ch
            if file:
                try:
                    with Image.open(file) as im: pic=im.convert('RGB').resize((tile,tile),Image.NEAREST)
                    sheet.paste(pic,(x+14,top))
                except (OSError,ValueError): file=None
            if not file:
                draw.rectangle((x+14,top,x+14+tile,top+tile),outline=(110,110,120)); draw.text((x+24,top+tile//2-8),'no example yet',font=small,fill=(150,150,160))
            words=title.split(' '); lines=['']
            for w in words:
                if len(lines[-1])+len(w)>16 and lines[-1]: lines.append(w)
                else: lines[-1]=(lines[-1]+' '+w).strip()
            for i,line in enumerate(lines[:3]): draw.text((x+4,top+tile+4+i*15),line,font=small,fill=(230,230,235))
        y+=-(-len(items)//columns)*ch+4
    path=Path(path); path.parent.mkdir(parents=True,exist_ok=True); sheet.save(path,format='PNG'); return path


def live_sheet(path,review=REVIEW,folder=None,exclude=()):
    """The contact sheet of the pane form: all rune types, then all states, with their names. EXCLUDE: see describe()."""
    import tempfile
    folder=Path(folder) if folder else Path(tempfile.mkdtemp(prefix='ask-user-sheet-'))
    types=type_examples(review,folder,exclude); states=describe(review,folder,exclude)
    return contact_sheet([('Rune types',[(TYPE_TITLES[b],types[b]) for b in TYPE_TITLES]),
                          ('Rune states',[(states[n]['title'],states[n]['image']) for n in STATES])],path)


def archive_sheet(path):
    """Every saved example in fixtures/review-states under its state name and title (for a human check)."""
    items=[(f"{n}: {STATE_TITLES.get(n,n.replace('_',' ').capitalize())}",str(ARCHIVED_EXAMPLES/(n+'.png')) if (ARCHIVED_EXAMPLES/(n+'.png')).is_file() else None)
           for n in STATES if n!='new']
    return contact_sheet([('Saved examples (fixtures/review-states): does each picture match its title?',items)],path)


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--review',type=Path,default=REVIEW); p.add_argument('--out',type=Path)
    p.add_argument('--sheet',type=Path,help='write the contact sheet (types and states with names) to this PNG')
    p.add_argument('--archive-sheet',type=Path,help='write a contact sheet of fixtures/review-states to this PNG')
    a=p.parse_args(argv)
    if a.archive_sheet: print(archive_sheet(a.archive_sheet)); return 0
    if a.sheet: print(live_sheet(a.sheet,a.review,a.out)); return 0
    print(json.dumps(describe(a.review,a.out),ensure_ascii=False)); return 0


if __name__=='__main__':
    for stream in (sys.stdout,sys.stderr):
        if hasattr(stream,'reconfigure'): stream.reconfigure(encoding='utf-8')
    sys.exit(main())
