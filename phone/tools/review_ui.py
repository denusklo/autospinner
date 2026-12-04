"""Serve the local human review queue. Python standard library only."""
import argparse
from hashlib import sha256
from html import escape
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import secrets
from urllib.parse import parse_qs, urlsplit

from labelled import catalogue, sample_key
from review_queue import BASES, STATES, HANDLING, REPO, REVIEW, human_label, item, ordered, sheet

CSS='''*{box-sizing:border-box}body{margin:0;background:#e9edf3;color:#162840;font:16px/1.5 "Segoe UI",sans-serif}main{max-width:1000px;margin:auto;padding:18px}header{display:flex;align-items:baseline;gap:1em;border-bottom:2px solid #607493}h1{font:600 28px Georgia,serif;margin:.3em 0}h2{font-size:18px;margin:0}.desk{display:grid;grid-template-columns:minmax(180px,340px) 1fr;gap:24px;margin-top:18px}.screen{background:#24384e;display:block;width:100%;max-height:74vh}.lens{display:flex;align-items:center;gap:18px}.lens img{width:112px;image-rendering:pixelated;border:3px solid #674481}p{max-width:60ch}fieldset{border:0;padding:0;margin:16px 0}label{display:block;margin:8px 0;font-weight:600}select,input,textarea{display:block;padding:8px;margin-top:3px;max-width:100%;width:100%;font:inherit;background:white;color:inherit;border:1px solid #607493}nav{display:flex;align-items:center;gap:18px;margin:16px 0}button{font:inherit;padding:8px 22px;background:#344d71;color:white;border:0;cursor:pointer}a{color:#324d78}:focus-visible{outline:3px solid #945f00;outline-offset:2px}small{overflow-wrap:anywhere}.hint{color:#485971}textarea{min-height:65px}@media(max-width:620px){.desk{grid-template-columns:1fr}.screen{max-height:42vh}}'''


def esc(s): return escape(str(s or ''),quote=True)


def select(name,title,opts,current):
    return f'<label>{title}<select required name="{name}"><option value="">Choose…</option>'+''.join(
        f'<option value="{esc(v)}"'+(' selected' if v==current else '')+f'>{esc(v.title())}</option>' for v in opts)+'</select></label>'


def page(review,key,token):
    queue=ordered(review); ids=[k for k,_ in queue]; saved=sheet(review)
    head='<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Rune and portrait review</title><style>'+CSS+'</style><main>'
    verified=catalogue(review.parent/'labelled')
    head+=f'<p>Verified samples in the portable dataset: {len(verified)}.</p>'
    if not ids: return head+'<h1>No items to review</h1><p>Collect a saved turn or add a question first.</p></main></html>'
    if key is None: key=next((k for k in ids if not saved[k].get('who')),ids[0])
    if key not in ids: raise ValueError('Unknown review item.')
    i=ids.index(key); r=queue[i][1]; entry=saved[key]; card=r['kind']=='portraits'; x,y=r['col'],r['row']; noun='Card' if card else 'Rune'
    prior=verified.get(sample_key(r))
    if prior and not entry.get('label'):
        entry=dict(entry,label=prior['card_name'],base=prior['type'],state=prior['state'],handling=prior['handling'])
    sx,sy,w=(116+211*x-58,r['center_y']-58,116) if card else (180*x,1240+180*y,180)
    image=f'/image/{key}/screen'; detail=f'/image/{key}/detail'; crop=f'/image/{key}/crop'
    out=head+f'<header><h1>Recognition review</h1><span>{i+1} of {len(ids)}</span></header><div class="desk"><section><svg class="screen" viewBox="0 0 1080 2340" role="img" aria-label="{noun} at column {x}, row {y}"><image href="{image}" width="1080" height="2340"/><rect x="{sx}" y="{sy}" width="{w}" height="{w}" fill="none" stroke="#182638" stroke-width="13"/><rect x="{sx}" y="{sy}" width="{w}" height="{w}" fill="none" stroke="#ffe571" stroke-width="7"/></svg><a href="{image}">Open full screen</a></section>'
    out+=f'<section><div class="lens"><img src="{crop}" alt="Enlarged {noun.lower()} crop"><div><h2>{noun} at ({x}, {y})</h2><small>{esc(r["run"])}</small></div></div><p class="hint">{esc(", ".join(r["flags"]))}</p>'
    if 'detail' in r['files']: out+=f'<p><a href="{detail}">Open card detail</a></p>'
    out+=f'<form method="post" action="/save"><input type="hidden" name="token" value="{token}"><input type="hidden" name="id" value="{key}">'
    if card: out+=f'<label>Card name<input required maxlength="160" name="name" value="{esc(entry.get("label") or r.get("ocr"))}"></label>'
    else:
        state=entry.get('state'); out+=select('base','Rune type',BASES,entry.get('base'))+select('state','State',STATES,state if not state or state in STATES else 'new')
        out+=f'<label>Name of new state<input name="new_state" maxlength="80" value="{esc(state if state not in STATES else "")}"></label>'+select('handling','Handling',HANDLING,entry.get('handling'))
    out+=f'<p>Save only verified game names and states. Save writes only to the local review sheet. Offline import can publish verified labels and crops. Remarks stay local.</p><label>Remarks<textarea name="remarks" maxlength="1500">{esc(entry.get("remarks"))}</textarea></label>'
    out+='<nav><button type="submit">Save</button>'
    if i+1<len(ids): out+=f'<a href="/?id={ids[i+1]}">Skip</a>'
    else: out+='<a href="/end">Skip</a>'
    if i: out+=f'<a href="/?id={ids[i-1]}">Back</a>'
    else: out+='<span aria-disabled="true">Back</span>'
    return out+'</nav></form><small>Labels do not authorize game input.</small></section></div></main></html>'


def image_bytes(review,key,target,archive):
    r=item(review,key)
    if target=='crop': path=review/'items'/key/'crop.png'
    elif target in ('screen','detail'):
        k=('grid' if r['kind']=='portraits' else 'pre') if target=='screen' else 'detail'
        if k not in r['files']: raise ValueError('No such image.')
        path=Path(r['files'][k]).resolve()
        if not path.is_relative_to(archive.resolve()) or path.suffix.lower() not in ('.png','.jpg','.jpeg'): raise ValueError('Not an archive image.')
    else: raise ValueError('Unknown image.')
    raw=path.read_bytes()
    if target!='crop' and sha256(raw).hexdigest()!=r['frame' if target=='screen' else 'detail_hash']: raise ValueError('Source image changed.')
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
            if u.path=='/': self.reply(200,page(self.server.review,parse_qs(u.query).get('id',[None])[0],self.server.token),'text/html; charset=utf-8')
            elif u.path.startswith('/image/'):
                _,_,key,target=u.path.split('/'); raw,mime=image_bytes(self.server.review,key,target,self.server.archive); self.reply(200,raw,mime)
            elif u.path=='/end': self.reply(200,'<p>End of this review pass. <a href="/">Return to the queue</a>.</p>','text/html; charset=utf-8')
            else: self.send_error(404)
        except (OSError,ValueError,KeyError): self.send_error(404,'Item or image unavailable')

    def do_POST(self):
        if self.path!='/save' or self.headers.get('Host')!=self.host() or self.headers.get('Origin','http://'+self.host())!='http://'+self.host(): return self.send_error(403)
        try:
            n=int(self.headers.get('Content-Length',0));
            if not 0<n<=16384 or self.headers.get_content_type()!='application/x-www-form-urlencoded': return self.send_error(400)
            values=parse_qs(self.rfile.read(n).decode(),keep_blank_values=True,strict_parsing=True,max_num_fields=12)
            if any(len(v)!=1 for v in values.values()): raise ValueError('Duplicate form field.')
            form={k:v[0] for k,v in values.items()}
            if not secrets.compare_digest(form.pop('token',''),self.server.token): return self.send_error(403)
            key=form.pop('id'); ids=[k for k,_ in ordered(self.server.review)]; i=ids.index(key)
            human_label(self.server.review,key,form)
            self.send_response(303); self.send_header('Location','/?id='+ids[i+1] if i+1<len(ids) else '/end'); self.end_headers()
        except (KeyError,OSError,ValueError) as e: self.send_error(400,explain=esc(e))


def server(port=8765,review=REVIEW,archive=REPO/'phone/screenshots'):
    http=HTTPServer(('127.0.0.1',port),Handler); http.review=review; http.archive=archive; http.token=secrets.token_hex(32); return http


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--port',type=int,default=8765); p.add_argument('--rules',action='store_true',help='Print user-confirmed new states for the commander to document.'); a=p.parse_args()
    if a.rules:
        for key,r in sheet(REVIEW).items():
            if r.get('who')=='user' and r.get('state') and r['state'] not in STATES:
                print(f"{key} | {r['state']} | {r['handling']} | {r['remarks']} | {r['evidence']}")
        raise SystemExit(0)
    with server(a.port) as http:
        print(f'Open http://127.0.0.1:{http.server_port}/ (Ctrl+C to stop).',flush=True)
        try: http.serve_forever()
        except KeyboardInterrupt: pass
