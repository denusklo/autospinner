"""Serve the local human review queue with the standard-library HTTP server."""
import argparse
from datetime import datetime
from io import BytesIO
from hashlib import sha256
from html import escape
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import re
import secrets
import sys
from urllib.parse import parse_qs, urlsplit

from PIL import Image
import layout

BOARD = layout.load().board()   # origin and cell size from layouts/CURRENT

from labelled import catalogue, image as verified_image, require_item_evidence, sample_key, text
from review_queue import BASES, STATES, HANDLING, REPO, REVIEW, QuestionIndex, answered, human_label, item, ordered, prompt_version, rune_label, sheet, state_names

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

CSS='''*{box-sizing:border-box}body{margin:0;background:#e9edf3;color:#162840;font:16px/1.5 "Segoe UI",sans-serif}main{max-width:1000px;margin:auto;padding:18px}header{display:flex;align-items:baseline;gap:1em;border-bottom:2px solid #607493}h1{font:600 28px Georgia,serif;margin:.3em 0}h2{font-size:18px;margin:0}.desk{display:grid;grid-template-columns:minmax(180px,340px) 1fr;gap:24px;margin-top:18px}.screen{background:#24384e;display:block;width:100%;max-height:74vh}.lens{display:flex;align-items:center;gap:18px}.lens img{width:112px;image-rendering:pixelated;border:3px solid #674481}p{max-width:60ch}fieldset{border:0;padding:0;margin:16px 0}label{display:block;margin:8px 0;font-weight:600}select,input,textarea{display:block;padding:8px;margin-top:3px;max-width:100%;width:100%;font:inherit;background:white;color:inherit;border:1px solid #607493}nav{display:flex;align-items:center;gap:18px;margin:16px 0}button{font:inherit;padding:8px 22px;background:#344d71;color:white;border:0;cursor:pointer}a{color:#324d78}:focus-visible{outline:3px solid #945f00;outline-offset:2px}small{overflow-wrap:anywhere}.hint{color:#485971}textarea{min-height:65px}@media(max-width:620px){.desk{grid-template-columns:1fr}.screen{max-height:42vh}}'''


def esc(s): return escape(str(s or ''),quote=True)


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


def state_choices(review,verified,current,queue,saved):
    issues=set(); examples={}; items=dict(queue)
    def offer(state,src,caption,frame):
        for name in state_names(state):
            # This documented skill-491 frame shows the first turn, before the ice hardens.
            # Its original user labels say 'frozen'. Change only which example is displayed.
            if name=='frozen' and frame=='22cb1e39d8e396ff2390fe15b805104435432f69f046b5c920996b67b7c8438b':
                examples.setdefault('iced',(src,'First turn of skill 491 (legacy Frozen label)'))
            else: examples.setdefault(name if name in STATES else 'new',(src,caption))
    for sample,key,state in example_candidates(review,verified,queue,saved,issues):
        try:
            if key:
                local_crop(review,key,items[key]); offer(state,f'/image/{key}/crop','Local user example: '+state,items[key]['frame'])
            else:
                row=verified[sample]; verified_image(review.parent/'labelled',row)
                offer(state,'/example/verified/'+sample,'Verified: '+state,row['frame'])
        except (OSError,ValueError): issues.add(key or sample)

    selected={name if name in STATES else 'new' for name in current}
    parts=['<fieldset><legend>Rune states (select at least one)</legend><div class="states">']
    for state in STATES:
        src,caption=examples.get(state,(None,''))
        if not src and (ARCHIVED_EXAMPLES/(state+'.png')).is_file():
            src='/example/archive/'+state; caption='Saved example: '+state
        checked=' checked' if state in selected else ''
        preview=(f'<img width="54" height="54" src="{src}" alt="{esc(caption)}" title="{esc(caption)}">'
                 if src else '<small>No example yet</small>')
        title=STATE_TITLES.get(state,state.replace('_',' ').capitalize())
        parts.append(f'<label class="choice"><input type="checkbox" name="state" value="{state}"{checked}>{preview}'
                     f'<span><b>{title}</b><small>{STATE_HINTS[state]}</small>'
                     + (f'<small>{esc(caption)}</small>' if src and state=='new' else '')+'</span></label>')
    notice=('<p>Review these records before use as examples: '+', '.join(esc(k) for k in sorted(issues))+'.</p>') if issues else ''
    return ''.join(parts)+'</div></fieldset>'+notice


def example_bytes(review,source,key):
    if source=='archive' and key in STATES and key!='new': return (ARCHIVED_EXAMPLES/(key+'.png')).read_bytes()
    if source=='verified':
        root=review.parent/'labelled'; row=catalogue(root)[key]
        if row['type']!='portrait': return verified_image(root,row)
    raise ValueError('Unknown rune example.')


def select(name,title,opts,current):
    return f'<label>{title}<select required name="{name}"><option value="">Choose…</option>'+''.join(
        f'<option value="{esc(v)}"'+(' selected' if v==current else '')+f'>{esc(v.capitalize())}</option>' for v in opts)+'</select></label>'


VIEWS={'unanswered':'Unanswered','answered':'Answered','all':'All items'}


def queue_view(review,key,view):
    saved=sheet(review); queue=ordered(review,saved); index=QuestionIndex(review); prompts={}; blocked=set()
    for k,r in queue:
        try:
            prompt=index.prompt(k,r)
            if prompt: prompts[k]=prompt
        except ValueError: blocked.add(k)
    done={k for k,_ in queue if k not in blocked and answered(saved[k],prompts.get(k))}
    # Old direct item links also open saved answers. The root always shows pending items.
    if view is None: view='all' if key in done else 'unanswered'
    if view not in VIEWS: raise ValueError('Unknown queue view.')
    ids=[k for k,_ in queue if view=='all' or ((k in done)==(view=='answered'))]
    if key is not None and key not in ids: raise ValueError('Item is not in this view.')
    return queue,saved,prompts,done,index.errors,blocked,view,ids


def item_url(key,view): return f'/?id={key}&view={view}'


def actions(ids,i,view,position):
    skip=item_url(ids[i+1],view) if i+1<len(ids) else '/end?view='+view
    back=f'<a href="{esc(item_url(ids[i-1],view))}">Back</a>' if i else '<button type="button" disabled>Back</button>'
    return f'<nav aria-label="{position} form actions"><button type="submit">Save</button><a href="{esc(skip)}">Skip</a>{back}</nav>'


ARCHIVE=REPO/'phone/screenshots'
PROMPT_LINK=re.compile(r'\[([^\]\n]+)\]\(([^()\s]+)\)')


def prompt_image(review,meta,ref,archive):
    # Only relative image references in the same capture directory are supported.
    if not re.fullmatch(r'(?:\.\./)*[\w.-]+(?:/[\w.-]+)*\.(?:png|jpe?g)',ref,re.I): return None
    try:
        source=Path(meta['files']['grid' if meta['kind']=='portraits' else 'pre']).resolve()
        p=(review/'questions'/ref).resolve()
        if not p.is_relative_to(archive.resolve()) or p.parent!=source.parent or p.stat().st_size>20_000_000: return None
        raw=p.read_bytes()
        with Image.open(BytesIO(raw),formats=['PNG','JPEG']) as im:
            mime=Image.MIME[im.format]; im.verify()
        return raw,mime
    except (OSError,ValueError,RuntimeError,SyntaxError,Image.DecompressionBombError): return None


def prompt_content(review,key,meta,prompt,archive,wanted=None):
    parts=[]; end=0
    for m in PROMPT_LINK.finditer(prompt):
        parts.append(esc(prompt[end:m.start()])); end=m.end(); image=prompt_image(review,meta,m[2],archive)
        if not image: parts.append(esc(m[0])); continue
        checksum=sha256(image[0]).hexdigest()
        if wanted==checksum: return image
        parts.append(f'<a href="/evidence/{key}/{checksum}">{esc(m[1])}</a>')
    if wanted is not None: raise ValueError('Unknown question image.')
    return ''.join(parts)+esc(prompt[end:])


def page(review,key,token,view=None,archive=ARCHIVE):
    queue,saved,prompts,done,errors,blocked,view,ids=queue_view(review,key,view); items=dict(queue)
    style=CSS+'''nav{flex-wrap:wrap}a[aria-current]{font-weight:bold;text-decoration-thickness:3px}.badge{background:#dce7e5;color:#1b4941;padding:.15em .55em;border-radius:.4em;font-size:.86em}.prompt{white-space:pre-wrap;overflow-wrap:anywhere}summary{cursor:pointer}legend{font-weight:600}.states{display:grid;gap:5px}.choice{display:grid;grid-template-columns:1.2em 54px 1fr;gap:10px;align-items:center;margin:0;padding:5px;border:1px solid #c5cfda;cursor:pointer}.choice:has(:checked){background:#fff;border-color:#324d78}.choice input{margin:0}.choice img{border-radius:4px}.choice small{display:block;font-weight:400;line-height:1.35}'''
    head='<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Rune and portrait review</title><style>'+style+'</style><main>'
    head+='<nav aria-label="Queue filter">'+''.join(f'<a href="/?view={v}"'+(' aria-current="page"' if v==view else '')+f'>{title}</a>' for v,title in VIEWS.items())+'</nav>'
    if errors: head+='<p>Repair question summaries: '+', '.join(map(esc,sorted(errors)))+'.</p>'
    verified=catalogue(review.parent/'labelled')
    head+=f'<p>Verified samples in the portable dataset: {len(verified)}.</p>'
    if not ids: return head+f'<h1>No items in this view</h1><p>{VIEWS[view]}: 0. Use the queue filter to change views.</p></main></html>'
    def badge(k):
        return '<span class="badge">'+('Answered <time>'+esc(saved[k]['time'])+'</time>' if k in done else 'Unanswered')+'</span>'
    def title(k):
        r=items[k]; noun='Question' if k in prompts else 'Card' if r['kind']=='portraits' else 'Rune'
        return f'{noun} ({r["col"]}, {r["row"]}) · {esc(r["run"])}'
    head+=f'<details><summary>{VIEWS[view]} ({len(ids)})</summary><ul>'+''.join(f'<li><a href="{esc(item_url(k,view))}">{title(k)}</a> {badge(k)}</li>' for k in ids)+'</ul></details>'
    if key is None: key=ids[0]
    if key in blocked: return head+'<p>This item is unavailable until its question summary is repaired.</p></main></html>'
    i=ids.index(key); r=items[key]; entry=saved[key]; card=r['kind']=='portraits'; x,y=r['col'],r['row']; noun='Card' if card else 'Rune'
    prompt=prompts.get(key); prior=None if prompt else verified.get(sample_key(r))
    if prior and not entry.get('label'):
        entry=dict(entry,label=prior['card_name'],base=prior['type'],state=prior['state'],handling=prior['handling'])
    sx,sy,w=(116+211*x-58,r['center_y']-58,116) if card else (BOARD['left']+BOARD['cell']*x,BOARD['top']+BOARD['cell']*y,BOARD['cell'])
    image=f'/image/{key}/screen'; detail=f'/image/{key}/detail'; crop=f'/image/{key}/crop'
    out=head+f'<header><h1>Recognition review</h1><span>{i+1} of {len(ids)}</span>{badge(key)}</header><div class="desk"><section><svg class="screen" viewBox="0 0 1080 2340" role="img" aria-label="{noun} at column {x}, row {y}"><image href="{image}" width="1080" height="2340"/><rect x="{sx}" y="{sy}" width="{w}" height="{w}" fill="none" stroke="#182638" stroke-width="13"/><rect x="{sx}" y="{sy}" width="{w}" height="{w}" fill="none" stroke="#ffe571" stroke-width="7"/></svg><a href="{image}">Open full screen</a></section>'
    out+=f'<section><div class="lens"><img src="{crop}" alt="Enlarged {noun.lower()} crop"><div><h2>{noun} at ({x}, {y})</h2><small>{esc(r["run"])}</small></div></div><p class="hint">{esc(", ".join(r["flags"]))}</p>'
    if 'detail' in r['files']: out+=f'<p><a href="{detail}">Open card detail</a></p>'
    out+=f'<form method="post" action="/save"><input type="hidden" name="token" value="{token}"><input type="hidden" name="id" value="{key}">'
    out+=f'<input type="hidden" name="view" value="{view}">'+actions(ids,i,view,'Top')
    if prompt:
        out+=f'<h2>Question</h2><p class="prompt">{prompt_content(review,key,r,prompt,archive)}</p><input type="hidden" name="question_version" value="{prompt_version(prompt)}">'
        out+=f'<label>Your answer<textarea required name="answer" maxlength="3000">{esc(entry.get("answer") if key in done else "")}</textarea></label>'
    elif card: out+=f'<label>Card name<input required maxlength="160" name="name" value="{esc(entry.get("label") or r.get("ocr"))}"></label>'
    else:
        try: states=state_names(entry['state']) if entry.get('state') else []
        except ValueError: states=[]  # Leave a malformed answer unchecked for repair.
        out+=select('base','Rune type',BASES,entry.get('base'))+state_choices(review,verified,states,[(k,m) for k,m in queue if k not in prompts and k not in blocked],saved)
        custom=next((s for s in states if s not in STATES),'')
        out+=f'<label>Name of new state<input name="new_state" maxlength="80" value="{esc(custom)}"></label>'
        out+=select('handling','Handling',HANDLING,entry.get('handling') if key in done else None)
    note=('Your answer closes this question. It stays local and does not authorize game actions.' if prompt else
          'Save writes to the local review sheet. Offline import can publish verified labels and crops. Remarks stay local.')
    remarks=entry.get('remarks') if not prompt or key in done else ''
    out+=f'<p>{note}</p><label>Remarks<textarea name="remarks" maxlength="1500">{esc(remarks)}</textarea></label>'
    out+=actions(ids,i,view,'Bottom')
    return out+'</form><small>Labels do not authorize game input.</small></section></div></main></html>'


def image_bytes(review,key,target,archive):
    r=item(review,key)
    if target=='crop':
        if r['kind']=='cells': require_item_evidence(review,r,r['files']['pre'])
        return local_crop(review,key,r),'image/png'
    if target in ('screen','detail'):
        k=('grid' if r['kind']=='portraits' else 'pre') if target=='screen' else 'detail'
        if k not in r['files']: raise ValueError('No such image.')
        path=Path(r['files'][k]).resolve()
        if not path.is_relative_to(archive.resolve()) or path.suffix.lower() not in ('.png','.jpg','.jpeg'): raise ValueError('Not an archive image.')
    else: raise ValueError('Unknown image.')
    raw=path.read_bytes()
    if sha256(raw).hexdigest()!=r['frame' if target=='screen' else 'detail_hash']: raise ValueError('Source image changed.')
    if raw.startswith(b'\x89PNG\r\n\x1a\n'): return raw,'image/png'
    if raw.startswith(b'\xff\xd8\xff'): return raw,'image/jpeg'
    raise ValueError('Not an image.')


class Handler(BaseHTTPRequestHandler):
    def reply(self,status,data,mime):
        if isinstance(data,str): data=data.encode('utf-8')
        self.send_response(status); self.send_header('Content-Type',mime); self.send_header('Content-Length',str(len(data)))
        self.send_header('Cache-Control','no-store'); self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Content-Security-Policy',"default-src 'none'; img-src 'self'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'"); self.end_headers(); self.wfile.write(data)

    def host(self): return f'127.0.0.1:{self.server.server_port}'

    def do_GET(self):
        if self.headers.get('Host')!=self.host(): return self.send_error(403)
        try:
            u=urlsplit(self.path)
            query=parse_qs(u.query); view=query.get('view',[None])[0]
            if view is not None and view not in VIEWS: raise ValueError('Unknown queue view.')
            if u.path=='/': self.reply(200,page(self.server.review,query.get('id',[None])[0],self.server.token,view,self.server.archive),'text/html; charset=utf-8')
            elif u.path.startswith('/evidence/'):
                _,_,key,wanted=u.path.split('/'); review=self.server.review; meta=item(review,key)
                prompt=QuestionIndex(review).prompt(key,meta)
                if not prompt or not re.fullmatch('[0-9a-f]{64}',wanted): raise ValueError('Unknown question image.')
                raw,mime=prompt_content(review,key,meta,prompt,self.server.archive,wanted); self.reply(200,raw,mime)
            elif u.path.startswith('/example/'):
                _,_,source,key=u.path.split('/'); self.reply(200,example_bytes(self.server.review,source,key),'image/png')
            elif u.path.startswith('/image/'):
                _,_,key,target=u.path.split('/'); raw,mime=image_bytes(self.server.review,key,target,self.server.archive); self.reply(200,raw,mime)
            elif u.path=='/end': self.reply(200,f'<p>End of this review pass. <a href="/?view={view or "unanswered"}">Return to the queue</a>.</p>','text/html; charset=utf-8')
            else: self.send_error(404)
        except (OSError,ValueError,KeyError): self.send_error(404,'Item or image unavailable')

    def do_POST(self):
        try: n=int(self.headers.get('Content-Length',0))
        except ValueError: n=0
        body=self.rfile.read(n) if 0<n<=65536 else b''  # read the body first: replying early and closing on unread data resets the connection
        if self.path!='/save' or self.headers.get('Host')!=self.host() or self.headers.get('Origin','http://'+self.host())!='http://'+self.host(): return self.send_error(403)
        try:
            if not 0<n<=65536 or self.headers.get_content_type()!='application/x-www-form-urlencoded': return self.send_error(400)
            values=parse_qs(body.decode(),keep_blank_values=True,strict_parsing=True,max_num_fields=len(STATES)+8)
            if any(len(v)!=1 for k,v in values.items() if k!='state'): raise ValueError('Duplicate form field.')
            form={k:v if k=='state' else v[0] for k,v in values.items()}
            if not secrets.compare_digest(form.pop('token',''),self.server.token): return self.send_error(403)
            key=form.pop('id'); *_,view,ids=queue_view(self.server.review,key,form.pop('view',None)); i=ids.index(key)
            human_label(self.server.review,key,form)
            learn=getattr(self.server,'learn',None)
            if learn:
                try: learn(self.server.review,key)  # the answer must reach the classifier (learn.py); never fail the save
                except Exception as e: print('learn step failed:',e,file=sys.stderr)
            destination=item_url(ids[i+1],view) if i+1<len(ids) else '/?view='+view
            self.send_response(303); self.send_header('Location',destination); self.end_headers()
        except (KeyError,OSError,ValueError) as e: self.send_error(400,explain=esc(e))


def background_learn(review,key):
    """Run learn.py for one saved answer in a separate process: the page answers at once, the log is review/learn.log."""
    import subprocess
    log=open(Path(review)/'learn.log','ab')
    subprocess.Popen([sys.executable,'-B',str(Path(__file__).with_name('learn.py')),'answer',key,'--review',str(review),'--datasets',str(Path(review).parent),'--wait','60'],
                     stdout=log,stderr=log,stdin=subprocess.DEVNULL)


def server(port=8765,review=REVIEW,archive=REPO/'phone/screenshots',learn=None):
    http=HTTPServer(('127.0.0.1',port),Handler); http.review=review; http.archive=archive; http.token=secrets.token_hex(32); http.learn=learn; return http


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--port',type=int,default=8765); p.add_argument('--rules',action='store_true',help='Print user-confirmed new states for the commander to document.'); a=p.parse_args()
    if a.rules:
        for key,r in sheet(REVIEW).items():
            if r.get('source')=='user' and r.get('who')=='user' and r.get('state'):
                for name in state_names(r['state']):
                    if name not in STATES: print(f"{key} | {name} | {r['handling']} | {r['remarks']} | {r['evidence']}")
        raise SystemExit(0)
    with server(a.port,learn=background_learn) as http:
        print(f'Open http://127.0.0.1:{http.server_port}/ (Ctrl+C to stop).',flush=True)
        try: http.serve_forever()
        except KeyboardInterrupt: pass
