"""Exercise question creation, loopback routes and human labels without a browser."""
from http.client import HTTPConnection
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


def exercise(root):
    review=root/'review'; run=root/'archive'/'battle'; run.mkdir(parents=True)
    (run/'ref.png').write_bytes((f.ARCHIVE/'celestial-local-20261204-0919/t2/ref.png').read_bytes())
    md,ids=ask_user.ask(run,['1,0','2,2'],review=review); key=ids[0]
    assert all(k in md.read_text() for k in ids) and len(q.sheet(review))==2
    assert key in ui.page(review,key,'token') and 'x="180" y="1240"' in ui.page(review,key,'token')
    def files(): return {p.relative_to(root).as_posix():f.digest(p) for p in root.rglob('*') if p.is_file()}
    before=files()
    h=ui.server(0,review,root/'archive'); t=Thread(target=h.serve_forever,daemon=True); t.start()
    def req(method,path,data=None,headers=None):
        c=HTTPConnection('127.0.0.1',h.server_port,timeout=3); c.request(method,path,data,headers or {}); resp=c.getresponse(); result=resp.status,resp.read(); c.close(); return result
    form=dict(id=key,base='light',state='new',new_state='test-only halo',handling='do not touch',remarks='Test only: <sample>')
    typ={'Content-Type':'application/x-www-form-urlencoded'}
    try:
        assert h.server_address[0]=='127.0.0.1'
        assert req('GET','/?id='+key)[0]==200 and req('GET','/image/'+key+'/screen')[1].startswith(b'\x89PNG')
        assert req('GET','/image/'+key+'/crop')[0]==200 and req('GET','/etc/passwd')[0]==404
        assert req('GET','/',headers={'Host':'elsewhere'})[0]==403
        assert req('POST','/save',urlencode(form),typ)[0]==403
        form['token']=h.token
        assert req('POST','/save',urlencode(form),dict(typ,Origin='https://other.invalid'))[0]==403
        assert req('POST','/save',urlencode(form),typ)[0]==303
    finally: h.shutdown(); t.join(); h.server_close()
    after=files(); assert after.keys()==before.keys() and {k for k in before if before[k]!=after[k]}=={'review/labels.csv'}
    assert not (root/'labelled').exists(), 'HTTP Save must not publish any file.'
    # Publication is a separate offline operation, including unsupported human states.
    assert retrain.labelled.persist(review,q.sheet(review)[key],root/'labelled')
    public=ui.catalogue(root/'labelled'); [saved]=public.values()
    assert (saved['source'],saved['type'],saved['state'],saved['handling'])==('user-verified','light','test-only halo','do not touch')
    assert form['remarks'] not in (root/'labelled/labels.csv').read_text(encoding='utf-8')
    assert (root/'labelled'/saved['crop']).is_file() and 'portable dataset: 1.' in ui.page(review,key,'token')
    row=q.sheet(review)[key]; assert row['who']=='user' and row['time'] and row['state']=='test-only halo' and row['remarks']==form['remarks']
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
    with tempfile.TemporaryDirectory() as tmp: exercise(Path(tmp))
