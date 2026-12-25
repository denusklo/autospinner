"""Serve the local human review queue with the standard-library HTTP server."""
import argparse
from datetime import datetime
from io import BytesIO
from hashlib import sha256
from html import escape
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import os
import re
import secrets
import sys
from urllib.parse import parse_qs, urlsplit

from PIL import Image
import layout
from state_examples import ARCHIVED_EXAMPLES, STATE_HINTS, STATE_TITLES, describe, example_candidates, example_url, local_crop, pick  # one shared source of state examples and hints

BOARD = layout.load().board()   # origin and cell size from layouts/CURRENT

from labelled import catalogue, image as verified_image, require_item_evidence, sample_key, text
from review_queue import BASES, STATES, HANDLING, REPO, REVIEW, QuestionIndex, answered, human_label, item, ordered, prompt_version, rune_label, sheet, state_names


CSS='''*{box-sizing:border-box}body{margin:0;background:#e9edf3;color:#162840;font:16px/1.5 "Segoe UI",sans-serif}main{max-width:1000px;margin:auto;padding:18px}header{display:flex;align-items:baseline;gap:1em;border-bottom:2px solid #607493}h1{font:600 28px Georgia,serif;margin:.3em 0}h2{font-size:18px;margin:0}.desk{display:grid;grid-template-columns:minmax(180px,340px) 1fr;gap:24px;margin-top:18px}.screen{background:#24384e;display:block;width:100%;max-height:74vh}.lens{display:flex;align-items:center;gap:18px}.lens img{width:112px;image-rendering:pixelated;border:3px solid #674481}p{max-width:60ch}fieldset{border:0;padding:0;margin:16px 0}label{display:block;margin:8px 0;font-weight:600}select,input,textarea{display:block;padding:8px;margin-top:3px;max-width:100%;width:100%;font:inherit;background:white;color:inherit;border:1px solid #607493}nav{display:flex;align-items:center;gap:18px;margin:16px 0}button{font:inherit;padding:8px 22px;background:#344d71;color:white;border:0;cursor:pointer}a{color:#324d78}:focus-visible{outline:3px solid #945f00;outline-offset:2px}small{overflow-wrap:anywhere}.hint{color:#485971}textarea{min-height:65px}@media(max-width:620px){.desk{grid-template-columns:1fr}.screen{max-height:42vh}}'''


def esc(s): return escape(str(s or ''),quote=True)


def state_choices(review,verified,current,queue,saved):
    examples,issues=pick(review,verified,queue,saved)
    selected={name if name in STATES else 'new' for name in current}
    parts=['<fieldset><legend>Rune states (select at least one)</legend><div class="states">']
    for state in STATES:
        kind,ref,caption=examples.get(state,(None,None,''))
        src=example_url(kind,ref) if kind else None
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


ARCHIVE=Path(os.environ.get('TOS_SHOTS') or REPO/'phone/screenshots')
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


def pending_judge(review):
    """[record] of the provisional judge answers that wait for the user (work order 76); [] when the store cannot be read.
    Work order 145: the list also holds the answers of the phone app (who 'app': the user's own answers there; no model, no confidence)."""
    try:
        import judge_store
        return judge_store.pending(review)
    except (OSError,ValueError,KeyError,TypeError): return []


def from_app(r):
    """True for a provisional record that the phone app made (work order 145)."""
    return r.get('who')=='app'


def provisional_link(review):
    items=pending_judge(review); app=sum(1 for r in items if from_app(r))
    if app: return f'<a href="/provisional">Answers to confirm ({len(items)}: {len(items)-app} judge, {app} app)</a>'
    return f'<a href="/provisional">Judge answers to confirm ({len(items)})</a>'


def provisional_banner(review,key):
    for r in pending_judge(review):
        if r['key']==key and from_app(r):
            return (f'<p class="judge"><b>You answered this question in the phone app</b> (app answer: provisional, not confirmed on the PC, it trains nothing): type {esc(r["base"])}; '
                    f'states {esc(", ".join(r["states"]))}; handling {esc(r["handling"])}. Session folder {esc(r["session"])}, frame {esc(r["session_frame"])}, cell {esc(r["cell"])}. '
                    '<a href="/provisional">Confirm or reject it</a> or answer below (your answer replaces it).</p>')
        if r['key']==key:
            return (f'<p class="judge"><b>The judge model {esc(r["model"])} answered this question</b> (provisional, not your answer): type {esc(r["base"])}; '
                    f'states {esc(", ".join(r["states"]))}; handling {esc(r["handling"])}; confidence {r["confidence"]:.2f}. {esc(r["reason"])} '
                    '<a href="/provisional">Confirm or reject it</a> or answer below (your answer replaces it).</p>')
    return ''


JUDGE_CSS=('.card{display:grid;grid-template-columns:200px 1fr;gap:18px;border:1px solid #607493;background:#fff;padding:12px;margin:14px 0}'
           '.card img{width:180px;image-rendering:pixelated;border:3px solid #674481}.row{display:flex;gap:10px;flex-wrap:wrap;margin-top:10px}.row form{display:inline}')


def provisional_page(review,token):
    """The section 'Judge answers to confirm': each provisional answer with its picture; correct / wrong / skip (work order 76)."""
    import judge_store
    items=pending_judge(review)
    head=('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Judge answers</title><style>'
          +CSS+JUDGE_CSS+'</style><main><nav><a href="/">Review queue</a></nav><h1>Judge answers to confirm</h1>')
    head+=('<p>A judge model read these runes before you did. Its answer is <b>provisional</b>: it does not train the classifier and is not your answer. '
           '<b>Correct</b> turns it into your answer (it trains now). <b>Wrong</b> stops it at once, lists the moves that used it for the commander, and opens the normal form.</p>')
    if not items: return head+'<p>No provisional answers wait for you.</p></main></html>'
    if any(from_app(r) for r in items):
        head+=('<p>An answer marked <b>App</b> is YOUR OWN answer from the phone app: no judge model read that rune. It is provisional too: it trains nothing '
               'until you say <b>Correct</b> here. <b>Wrong</b> stops it at once and lists the moves that used it.</p>')
    for r in items:
        d=judge_store.describe(review,r); k=r['key']
        def button(verdict,label):
            return (f'<form method="post" action="/confirm"><input type="hidden" name="token" value="{token}"><input type="hidden" name="id" value="{k}">'
                    f'<input type="hidden" name="stamp" value="{esc(r["time"])}"><input type="hidden" name="verdict" value="{verdict}"><button type="submit">{label}</button></form>')
        if from_app(r):
            head+=(f'<section class="card"><img src="/image/{k}/crop" alt="Rune at column {d["col"]}, row {d["row"]}"><div>'
                   f'<h2>Column {d["col"]}, row {d["row"]}</h2><p>App (your answer in the phone app, not a judge model): type <b>{esc(r["base"])}</b>; '
                   f'states <b>{esc(", ".join(r["states"]))}</b>; handling <b>{esc(r["handling"])}</b>.</p>'
                   f'<p>Session folder {esc(r["session"])}, frame {esc(r["session_frame"])}, cell {esc(r["cell"])}.</p>'
                   f'<p class="hint">Moves that used it so far: {d["uses"]}. <a href="/image/{k}/screen">Open the full screen</a></p>'
                   f'<div class="row">{button("correct","Correct (my answer)")}{button("wrong","Wrong (I answer)")}{button("skip","Skip")}</div></div></section>')
            continue
        head+=(f'<section class="card"><img src="/image/{k}/crop" alt="Rune at column {d["col"]}, row {d["row"]}"><div>'
               f'<h2>Column {d["col"]}, row {d["row"]}</h2><p>Judge {esc(r["model"])}: type <b>{esc(r["base"])}</b>; states <b>{esc(", ".join(r["states"]))}</b>; '
               f'handling <b>{esc(r["handling"])}</b>; confidence {r["confidence"]:.2f}.</p><p>{esc(r["reason"])}</p>'
               f'<p class="hint">Moves that used it so far: {d["uses"]}. The judge was told: {esc(d["enemy_skill"]) or "only the pictures and the fixed rules (no enemy skill text)"}. '
               f'<a href="/image/{k}/screen">Open the full screen</a></p>'
               f'<div class="row">{button("correct","Correct (my answer)")}{button("wrong","Wrong (I answer)")}{button("skip","Skip")}</div></div></section>')
    return head+'</main></html>'


def settle_provisional(review,form,learn=None):
    """POST /confirm: correct -> the user's answer through human_label (it trains: LEARN hook); wrong -> the answer stops, the moves that used it are
    listed, and the caller opens the normal form; skip -> nothing. Returns the address to go to."""
    import judge_store
    key=form['id']; verdict=form['verdict']
    record=judge_store.load(review).get(key)
    if verdict not in ('correct','wrong','skip') or record is None or record['status']!='provisional' or judge_store.user_row(review,key) is not None:
        raise ValueError('There is no open provisional answer for this item.')
    if verdict=='skip': return '/provisional'
    judge_store.check_stamp(record,form.get('stamp'))   # the page may have been open for hours: the answer must be the one that was shown
    if verdict=='wrong':
        judge_store.mark_wrong(review,key); return f'/?id={key}&view=unanswered'
    f=judge_store.confirm_form(record,'page')
    human_label(review,key,dict(base=f['base'],state=f['states'],handling=f['handling'],remarks=f['remarks'],new_state=''))
    if learn:
        try: learn(review,key)
        except Exception as e: print('learn step failed:',e,file=sys.stderr)
    return '/provisional'


def page(review,key,token,view=None,archive=ARCHIVE):
    queue,saved,prompts,done,errors,blocked,view,ids=queue_view(review,key,view); items=dict(queue)
    style=CSS+'''nav{flex-wrap:wrap}a[aria-current]{font-weight:bold;text-decoration-thickness:3px}.badge{background:#dce7e5;color:#1b4941;padding:.15em .55em;border-radius:.4em;font-size:.86em}.prompt{white-space:pre-wrap;overflow-wrap:anywhere}summary{cursor:pointer}legend{font-weight:600}.states{display:grid;gap:5px}.choice{display:grid;grid-template-columns:1.2em 54px 1fr;gap:10px;align-items:center;margin:0;padding:5px;border:1px solid #c5cfda;cursor:pointer}.choice:has(:checked){background:#fff;border-color:#324d78}.choice input{margin:0}.choice img{border-radius:4px}.choice small{display:block;font-weight:400;line-height:1.35}'''
    head='<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Rune and portrait review</title><style>'+style+'</style><main>'
    head+='<nav aria-label="Queue filter">'+''.join(f'<a href="/?view={v}"'+(' aria-current="page"' if v==view else '')+f'>{title}</a>' for v,title in VIEWS.items())+provisional_link(review)+'</nav>'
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
    out+=provisional_banner(review,key)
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
            elif u.path=='/provisional': self.reply(200,provisional_page(self.server.review,self.server.token),'text/html; charset=utf-8')
            elif u.path=='/end': self.reply(200,f'<p>End of this review pass. <a href="/?view={view or "unanswered"}">Return to the queue</a>.</p>','text/html; charset=utf-8')
            else: self.send_error(404)
        except (OSError,ValueError,KeyError): self.send_error(404,'Item or image unavailable')

    def do_POST(self):
        try: n=int(self.headers.get('Content-Length',0))
        except ValueError: n=0
        body=self.rfile.read(n) if 0<n<=65536 else b''  # read the body first: replying early and closing on unread data resets the connection
        if self.path not in ('/save','/confirm') or self.headers.get('Host')!=self.host() or self.headers.get('Origin','http://'+self.host())!='http://'+self.host(): return self.send_error(403)
        try:
            if not 0<n<=65536 or self.headers.get_content_type()!='application/x-www-form-urlencoded': return self.send_error(400)
            values=parse_qs(body.decode(),keep_blank_values=True,strict_parsing=True,max_num_fields=len(STATES)+8)
            if any(len(v)!=1 for k,v in values.items() if k!='state'): raise ValueError('Duplicate form field.')
            form={k:v if k=='state' else v[0] for k,v in values.items()}
            if not secrets.compare_digest(form.pop('token',''),self.server.token): return self.send_error(403)
            if self.path=='/confirm':
                if set(form)!={'id','verdict','stamp'}: raise ValueError('Unexpected form fields.')
                destination=settle_provisional(self.server.review,form,getattr(self.server,'learn',None))
                self.send_response(303); self.send_header('Location',destination); self.end_headers(); return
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


def server(port=8765,review=REVIEW,archive=ARCHIVE,learn=None):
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
