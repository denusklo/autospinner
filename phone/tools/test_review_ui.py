"""Exercise question creation, loopback routes and human labels without a browser."""
import csv
from http.client import HTTPConnection
import re
from pathlib import Path
import tempfile
from threading import Thread
from urllib.parse import urlencode
from unittest.mock import patch
import ask_user
import feedback as f
import retrain
import review_queue as q
import review_ui as ui


def archive_examples():
    import cv2
    import numpy as np
    from build_cell_dataset import board_tokens
    fire='arena-run-20261203-192938'; ep3='enota3-20261202-234518'
    # State: (run, pre-move frame, same-board transcription, column, row, token).
    refs={
        'normal':(ep3,'boss','boss-board',0,0,'w'), 'shocked':(ep3,'boss','boss-board',1,2,'g^'),
        'enhanced':(fire,'fire-full','fire-board',0,2,'f'), 'weathered':(fire,'fire-full','fire-board',5,1,'gx!'),
        'frozen':('relics-20261204-1121/rank1','t2','w3-board',0,0,'h'),
        'locked':('celestial-20261204-0735','locks-ref','locks',0,0,'h'),
        'fogged':('enota9-20261203-114650','boss','boss',3,2,'d!'),
        'bubble':('enota7-20261203-112122','boss','boss',1,1,'lx!'),
        'shattered':('enota6-20261203-101435','boss','board',1,1,'hx!'),
    }
    assert refs.keys()==set(q.STATES)-{'new'}
    for state,(run,stem,board,x,y,token) in refs.items():
        src=f.ARCHIVE/run; assert board_tokens(src/(board+'.txt'))[6*y+x]==token
        im=cv2.imread(str(src/(stem+'.png'))); side=im.shape[1]//6; top=1240*side//180+y*side
        expected=cv2.resize(im[top:top+side,x*side:(x+1)*side],(64,64),interpolation=cv2.INTER_AREA)
        assert np.array_equal(cv2.imread(str(ui.ARCHIVED_EXAMPLES/(state+'.png'))),expected),state


def exercise(root):
    review=root/'review'; run=root/'archive'/'battle'; run.mkdir(parents=True)
    (run/'ref.png').write_bytes((f.ARCHIVE/'celestial-local-20261204-0919/t2/ref.png').read_bytes())
    md,ids=ask_user.ask(run,['1,0','2,2'],review=review); key=ids[0]
    assert all(k in md.read_text() for k in ids) and len(q.sheet(review))==2
    assert key in ui.page(review,key,'token') and 'x="180" y="1240"' in ui.page(review,key,'token')
    assert all(ui.STATE_HINTS[s] in ui.page(review,key,'token') for s in q.STATES)
    # The original four-column CSV still loads. No handling value is implicit.
    with (review/'labels.csv').open('w',newline='') as out:
        w=csv.DictWriter(out,fieldnames=q.FIELDS[:4]); w.writeheader(); w.writerows({'id':k} for k in ids)
    def check_handling(html):
        menu=html.split('name="handling">',1)[1].split('</select>',1)[0]
        assert re.findall(r'<option value="([^"]*)"',menu)==['',*q.HANDLING] and ' selected' not in menu
    check_handling(ui.page(review,key,'token'))
    for handling in q.HANDLING:
        q.human_label(review,ids[1],dict(base='fire',state='normal',handling=handling))
        assert q.sheet(review)[ids[1]]['handling']==handling
        old=ui.page(review,ids[1],'token'); check_handling(old)
        assert 'Previous handling: '+handling in old and 'name="state" value="normal" checked' in old
    def files(): return {p.relative_to(root).as_posix():f.digest(p) for p in root.rglob('*') if p.is_file()}
    before=files()
    h=ui.server(0,review,root/'archive'); t=Thread(target=h.serve_forever,daemon=True); t.start()
    def req(method,path,data=None,headers=None):
        c=HTTPConnection('127.0.0.1',h.server_port,timeout=3); c.request(method,path,data,headers or {}); resp=c.getresponse(); result=resp.status,resp.read(); c.close(); return result
    form=dict(id=key,base='light',state=['new','frozen','enhanced'],new_state='test-only halo',handling='do not touch',remarks='Test only: <sample>')
    compound='enhanced;frozen;test-only halo'
    typ={'Content-Type':'application/x-www-form-urlencoded'}
    try:
        assert h.server_address[0]=='127.0.0.1'
        status,html=req('GET','/?id='+key); assert status==200
        previews=re.findall(rb'<input type="checkbox" name="state" value="(\w+)"[^>]*><img[^>]* src="([^"]+)"',html)
        assert [s.decode() for s,url in previews]==list(q.STATES)
        for s,url in previews:
            code,png=req('GET',url.decode()); assert code==200 and png.startswith(b'\x89PNG')
            if s==b'new': assert url.decode()==f'/image/{key}/crop' and b'not a verified example' in html
            else: assert png==(ui.ARCHIVED_EXAMPLES/(s.decode()+'.png')).read_bytes()
        for path in ('/example/archive/new','/example/archive/../labels.csv','/example/verified/not-a-sample'):
            assert req('GET',path)[0]==404
        assert req('GET','/image/'+key+'/screen')[1].startswith(b'\x89PNG')
        assert req('GET','/image/'+key+'/crop')[0]==200 and req('GET','/etc/passwd')[0]==404
        assert req('GET','/',headers={'Host':'elsewhere'})[0]==403
        def post(fields,headers=typ): return req('POST','/save',urlencode(fields,doseq=True),headers)[0]
        assert post(form)==403
        form['token']=h.token
        assert post(form,dict(typ,Origin='https://other.invalid'))==403
        for invalid in [dict(state=[]),dict(state=['']),dict(state=['new','new']),dict(state='unknown state'),
                        dict(new_state='one;two'),dict(new_state=''),dict(handling=[]),dict(handling=''),
                        dict(handling='use state default'),dict(handling=['unknown',q.ORDINARY])]:
            assert post(dict(form,**invalid))==400,invalid
        assert files()==before
        assert post(dict(form,state=list(q.STATES)))==303  # All ten checkboxes fit in one POST.
        assert q.sheet(review)[key]['state']==';'.join((*q.STATES[:-1],form['new_state']))
        assert post(form)==303
        html=req('GET','/?id='+key)[1].decode(); check_handling(html)
        assert re.findall(r'name="state" value="(\w+)" checked',html)==['enhanced','frozen','new']
        assert 'name="new_state" maxlength="80" value="test-only halo"' in html
    finally: h.shutdown(); t.join(); h.server_close()
    after=files(); assert after.keys()==before.keys() and {k for k in before if before[k]!=after[k]}=={'review/labels.csv'}
    assert not (root/'labelled').exists(), 'HTTP Save must not publish any file.'
    # Publication is a separate offline operation, including unsupported human states.
    assert retrain.labelled.persist(review,q.sheet(review)[key],root/'labelled')
    public=ui.catalogue(root/'labelled'); [saved]=public.values()
    assert (saved['source'],saved['type'],saved['state'],saved['handling'])==('user-verified','light',compound,'do not touch')
    assert form['remarks'] not in (root/'labelled/labels.csv').read_text(encoding='utf-8')
    assert ui.page(review,key,'token').count('/example/verified/'+saved['sample'])==3
    assert not list(retrain.labelled.training(root/'labelled','cells'))
    assert ui.example_bytes(review,'verified',saved['sample'])==(root/'labelled'/saved['crop']).read_bytes()
    assert (root/'labelled'/saved['crop']).is_file() and 'portable dataset: 1.' in ui.page(review,key,'token')
    row=q.sheet(review)[key]; assert row['who']=='user' and row['time'] and row['state']==compound and row['label']=='light:'+compound and row['remarks']==form['remarks']
    assert retrain.admission(review,row) is None and '&lt;sample&gt;' in ui.page(review,key,'token')
    q.human_label(review,key,dict(base='light',state='normal',handling='unknown',remarks='Chat quotation for this test.'),'user-chat')
    assert retrain.admission(review,q.sheet(review)[key])[1]['source']=='user-chat'
    assert ask_user.ask(run,['1,0','2,2'],review=review)[1]==ids and q.sheet(review)[key]['source']=='user-chat'
    card=root/'archive'/'cards'; card.mkdir(); (card/'grid.png').write_bytes((f.ARCHIVE/'cards2-20261204-0316/d01-before.png').read_bytes())
    (card/'detail.png').write_bytes((f.ARCHIVE/'cards2-20261204-0316/d01-after.png').read_bytes())
    with patch.object(ask_user.screen,'engine',return_value=None),patch.object(ask_user,'label_detail',return_value={'ocr_name':'A <card>'}):
        _,[ck]=ask_user.ask(card,['0,0'],card=True,detail='detail.png',slot=1,review=review)
    html=ui.page(review,ck,'token'); assert 'A &lt;card&gt;' in html and 'dismantle' not in html and 'x="58" y="494"' in html
    q.human_label(review,ck,dict(name='Test portrait',remarks='Edited OCR')); assert retrain.admission(review,q.sheet(review)[ck])[1]['label']=='Test portrait'
    print('PASS: questions, coordinates, escaped labels, image routes, loopback-only writes, CSV preservation, new states and chat attribution.')
    # An OCR name that differs from a recognized portrait triggers review, not training.
    manifest=card/'feedback-portraits.csv'; manifest.write_text('grid,detail,col,row,slot,verified_name,source\ngrid.png,detail.png,0,0,1,,\n')
    v=f.features(f.portrait(f.screen.read_frame(card/'grid.png'),0,0)); gallery=[dict(gallery=True,slot='2',name='Different card',vector=v)]
    with patch.object(f,'advisory_gallery',return_value=gallery), patch.object(f,'detail_ocr',return_value=(f.digest(card/'detail.png'),{'ocr_name':'Detail name'})):
        [pid]=f.examine_portraits(card,review,lambda:None,root/'portraits'); meta=q.item(review,pid)
        assert meta['flags']==['portrait-vs-detail'] and meta['auto'] is None
        manifest.write_text('grid,detail,col,row,slot,verified_name,source\ngrid.png,detail.png,0,0,1,Detail name,detail.png\n')
        [pid]=f.examine_portraits(card,review,lambda:None,root/'portraits'); assert q.item(review,pid)['auto']['source']=='verified-detail'
        gallery[0]['name']='Detail name'
        [pid]=f.examine_portraits(card,review,lambda:None,root/'portraits'); assert q.item(review,pid)['flags']==['auto-spot-check']
    (run/'labels.txt').write_text(('wood:normal '*6+'\n')*5); (run/'proof.txt').write_text('test fixture')
    spec=dict(pre='ref.png',board='labels.txt',board_evidence='proof.txt')
    with patch.object(f,'predict',return_value=[('wood','normal',.99)]*30):
        picks=f.examine_turn(run,spec,review,None,{},'fixture',f.DATASETS/'cells')
        assert len(picks)==2 and all(q.item(review,k)['flags']==['auto-spot-check'] for k in picks)
        assert picks==f.examine_turn(run,spec,review,None,{},'fixture',f.DATASETS/'cells')
    print('PASS: small reproducible sample of otherwise unflagged automatic labels.')


if __name__=='__main__':
    archive_examples()
    with tempfile.TemporaryDirectory() as tmp: exercise(Path(tmp))
