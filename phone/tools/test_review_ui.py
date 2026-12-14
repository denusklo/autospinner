"""Exercise question creation, loopback routes and human labels without a browser."""
import csv
from http.client import HTTPConnection
import re
from pathlib import Path
import tempfile
from threading import Thread
from urllib.parse import urlencode
from unittest.mock import patch
# Port 0 = a free port per server (no shared port). A generous socket timeout only bounds a hang;
# it is never waited out, so a loaded machine cannot fail the test. serve_forever polls every 10 ms so shutdown is fast.
HTTP_TIMEOUT = 60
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
        'iced':('relics-20261204-1121/rank1','t2','w3-board',0,0,'h'),
        'locked':('celestial-20261204-0735','locks-ref','locks',0,0,'h'),
        'fogged':('enota9-20261203-114650','boss','boss',3,2,'d!'),
        'bubble':('enota7-20261203-112122','boss','boss',1,1,'lx!'),
        'shattered':('enota6-20261203-101435','boss','board',1,1,'hx!'),
    }
    # The older, board-file-backed examples retain their source positions.
    assert set(refs)<set(q.STATES)
    for state,(run,stem,board,x,y,token) in refs.items():
        src=f.ARCHIVE/run; assert board_tokens(src/(board+'.txt'))[6*y+x]==token
        im=cv2.imread(str(src/(stem+'.png'))); side=im.shape[1]//6; top=1240*side//180+y*side
        expected=cv2.resize(im[top:top+side,x*side:(x+1)*side],(64,64),interpolation=cv2.INTER_AREA)
        assert np.array_equal(cv2.imread(str(ui.ARCHIVED_EXAMPLES/(state+'.png'))),expected),state


# Additional fixtures come from visually reviewed cells. Never publish them as user answers.
# July: rose at P60's (1,0), shield rim, flames, and cyclone. December: the active
# Pandora box, held ice after the freeze turn, verified 災害, skill 285, start/end pins, puzzle rim.
EXAMPLE_SOURCES={
    'briar':('screenshots/20260712-151544_after-spin.png',1,0),
    'shield':('screenshots/20260712-190008_after-spin.png',1,3),
    'edge_no_clear':('screenshots/20260712-160600_after-spin.png',0,2),
    'hurricane':('hurricane_a.png',0,2),
    'race_mark':('screenshots/w5-20261206-021439/w5.png',2,0),
    'puzzle_outline':('screenshots/enota4-20261203-001504/pz.png',4,2),
    'frozen':('datasets/cells/disagreements/89ffaa477a7c3d15fecb4d257a4131916a54ac0436f1cac692b485377916ab37/1-2.png',None,None),
    'thorn':('datasets/cells/disagreements/466a3c6e33cfd279c98e0440cc190ed740a4e39fa00a177ae97169d2ba660210/0-1.png',None,None),
    'monochrome':('datasets/cells/disagreements/a09992b080a9598c6b3de02bbb59d1ad30100732f9f22595bb698e8ec238f3ff/0-2.png',None,None),
    'disaster_mark':('datasets/cells/enota8-20261203-113338/boss/5-2.png',None,None),
    'go':('datasets/cells/enota8-20261203-113338/boss/0-0.png',None,None),
    'end':('datasets/cells/enota8-20261203-113338/boss/5-4.png',None,None),
}


def example_path(source):
    """A builder worktree has no local data: TOS_SHOTS / TOS_CELLS_DATA point at the main folder's copy."""
    import os
    for prefix,env in (('screenshots/','TOS_SHOTS'),('datasets/cells/','TOS_CELLS_DATA')):
        if source.startswith(prefix) and os.environ.get(env): return Path(os.environ[env])/source[len(prefix):]
    local=q.REPO/'phone'/source
    if not local.exists() and os.environ.get('TOS_SHOTS') and (Path(os.environ['TOS_SHOTS']).parent/source).exists(): return Path(os.environ['TOS_SHOTS']).parent/source
    return local


def extra_examples():
    import cv2
    import numpy as np
    for state,(source,x,y) in EXAMPLE_SOURCES.items():
        im=cv2.imread(str(example_path(source))); assert im is not None,source
        if x is not None:
            side=im.shape[1]//6; top=1240*side//180+y*side; im=im[top:top+side,x*side:(x+1)*side]
        expected=cv2.resize(im,(64,64),interpolation=cv2.INTER_AREA)
        assert np.array_equal(cv2.imread(str(ui.ARCHIVED_EXAMPLES/(state+'.png'))),expected),state


def example_regressions(root):
    """Use two different cells. No private archive files are necessary for this test."""
    import cv2
    import numpy as np
    run=root/'run'; run.mkdir(); review=root/'review'; portable=root/'labelled'
    im=np.zeros((2340,1080,3),np.uint8); im[:,180:360]=(90,60,30)
    assert cv2.imwrite(str(run/'ref.png'),im)
    _,(key,other)=ask_user.ask(run,['0,0','1,0'],review=review)
    fields=dict(base='fire',state='normal',handling='unknown')
    q.human_label(review,key,fields)
    q.change(review,lambda rows: rows[key].update(time='2026-12-05T08:00:00+08:00'))
    assert retrain.labelled.persist(review,q.sheet(review)[key],portable)
    sample=ui.sample_key(q.item(review,key)); published='/example/verified/'+sample; local=f'/image/{key}/crop'
    q.human_label(review,key,dict(fields,state='curse',remarks='Synthetic correction.'))
    later='2026-12-05T01:00:00+00:00'  # Later than 08:00 at UTC+8.
    def update(**kwargs): q.change(review,lambda rows: rows[key].update(kwargs))
    def choice(html,name): return html.split('name="state" value="'+name+'"',1)[1].split('</label>',1)[0]
    h=ui.server(0,review,run); t=Thread(target=lambda: h.serve_forever(poll_interval=0.01),daemon=True); t.start()
    def request(method,path,data=None,headers=None):
        c=HTTPConnection(*h.server_address,timeout=HTTP_TIMEOUT)
        try:
            c.request(method,path,data,headers or {}); response=c.getresponse(); return response.status,response.read()
        finally: c.close()
    def page(item=other):
        code,raw=request('GET','/?id='+item); assert code==200; return raw.decode()
    try:
        update(time=later)
        source=run/'ref.png'
        for n,evidence in enumerate((source.resolve().as_posix(),'../run/ref.png')):
            update(evidence=evidence); html=page()
            assert local in choice(html,'curse') and published not in html, evidence
            assert '/example/archive/normal' in choice(html,'normal') and 'Review these records' not in html
            assert retrain.labelled.persist(review,q.sheet(review)[key],root/f'import-{n}')
        # Same basename and a valid PNG, but not the frame recorded for this item.
        other_run=root/'other-run'; other_run.mkdir()
        assert cv2.imwrite(str(other_run/'ref.png'),255-im)
        update(evidence='../other-run/ref.png'); html=page()
        assert published in choice(html,'normal') and 'No example yet' in choice(html,'curse')
        assert key in html.split('Review these records',1)[1].split('</p>',1)[0]
        try: retrain.labelled.persist(review,q.sheet(review)[key],root/'wrong-import')
        except ValueError as exc: assert 'Cite the saved image' in str(exc)
        else: raise AssertionError('Import accepted evidence from another frame.')
        assert not (root/'wrong-import').exists()
        update(evidence=str(source))
        assert local in choice(page(),'curse') and request('GET',local)[0]==200
        # Only the top of the source screenshot changes. The reviewed rune pixels stay the same.
        original_frame=source.read_bytes(); changed=im.copy(); changed[0,0]=(1,2,3)
        assert cv2.imwrite(str(source),changed)
        try:
            html=page()
            assert published in choice(html,'normal') and 'No example yet' in choice(html,'curse')
            assert key in html.split('Review these records',1)[1].split('</p>',1)[0]
            assert request('GET',local)[0]==404  # Even a link from the earlier page must refuse.
            try: retrain.labelled.persist(review,q.sheet(review)[key],root/'changed-import')
            except ValueError as exc: assert str(exc)=='Source frame changed.'
            else: raise AssertionError('Import accepted a replacement at the cited path.')
            assert not (root/'changed-import').exists()
        finally: source.write_bytes(original_frame)
        assert local in choice(page(),'curse') and request('GET',local)[0]==200
        update(time='2026-12-04T23:59:59+00:00'); html=page()
        assert published in choice(html,'normal') and 'No example yet' in choice(html,'curse')
        update(time='2026-12-05T00:00:00+00:00'); html=page()
        assert published not in html and 'No example yet' in choice(html,'curse')
        assert key in html.split('Review these records',1)[1].split('</p>',1)[0]
        update(time=later); crop=review/'items'/key/'crop.png'; original=crop.read_bytes()
        assert request('GET',local)==(200,original)
        crop.write_bytes((review/'items'/other/'crop.png').read_bytes())  # Valid PNG, wrong reviewed pixels.
        assert request('GET',local)[0]==404  # Refuse even a link from the earlier intact page.
        html=page(); assert 'No example yet' in choice(html,'curse') and published not in html and local not in html
        crop.write_bytes(original)
        update(state='curse;;briar',label='fire:curse;;briar'); html=page()
        assert key in html.split('Review these records',1)[1].split('</p>',1)[0]
        assert published in choice(html,'normal') and 'No example yet' in choice(html,'curse')
        assert ' checked' not in page(key)  # Repair requires an explicit choice.
        before=(review/'labels.csv').read_bytes(); catalogue_before=(portable/'labels.csv').read_bytes()
        data=urlencode(dict(fields,id=key,token=h.token,state='curse;;briar'))
        assert request('POST','/save',data,{'Content-Type':'application/x-www-form-urlencoded'})[0]==400
        try: retrain.labelled.persist(review,q.sheet(review)[key],portable)
        except ValueError: pass
        else: raise AssertionError('Import accepted a malformed state.')
        assert (review/'labels.csv').read_bytes()==before and (portable/'labels.csv').read_bytes()==catalogue_before
    finally: h.shutdown(); t.join(); h.server_close()
    print('PASS: latest answer per sample, verified local pixels, and repair notice for an invalid saved row.')


def decision_forms(root):
    import cv2
    import numpy as np
    run=root/'guild'; run.mkdir(); review=root/'review'
    assert cv2.imwrite(str(run/'grid.png'),np.zeros((2340,1080,3),np.uint8))
    md,[key]=ask_user.ask(run,['2,6'],card=True,review=review)
    for n in (4,5): assert cv2.imwrite(str(run/f'0{n}-after.png'),np.full((20,20,3),n,np.uint8))
    question=('Leave both missions open? <Read only> [material list](../../guild/04-after.png) '
              '[other backpack](../../guild/05-after.png) [unrelated](../../outside.png)')
    (root/'outside.png').write_bytes((run/'04-after.png').read_bytes())
    md.write_text(md.read_text(encoding='utf-8').replace(q.CARD_PROMPT,'Guild material: 30,208 EXP.\n\n'+question),encoding='utf-8')
    # Repeating collection must not overwrite the existing guild decision prompt.
    ask_user.ask(run,['2,6'],card=True,review=review)
    explicit,[other]=ask_user.ask(run,['2,0'],card=True,review=review,question='Inspect this choice?')
    h=ui.server(0,review,run); t=Thread(target=lambda: h.serve_forever(poll_interval=0.01),daemon=True); t.start()
    def req(path,data=None):
        c=HTTPConnection(*h.server_address,timeout=HTTP_TIMEOUT)
        try:
            body=urlencode(data) if data is not None else None
            c.request('POST' if body else 'GET',path,body,{'Content-Type':'application/x-www-form-urlencoded'})
            r=c.getresponse(); raw=r.read(); return r.status,r.getheader('Location'),raw if r.getheader('Content-Type')=='image/png' else raw.decode()
        finally: c.close()
    try:
        code,_,html=req('/?id='+key); assert code==200 and 'Unanswered (2)' in html
        assert 'Leave both missions open? &lt;Read only&gt;' in html and 'name="name"' not in html
        assert html.count('>Save</button>')==html.count('>Skip</a>')==html.count('>Back</a>')==2
        links=re.findall(r'<a href="(/evidence/[^"]+)">([^<]+)</a>',html)
        assert [title for _,title in links]==['material list','other backpack']
        for n,(url,_) in enumerate(links,4): assert req(url)[::2]==(200,(run/f'0{n}-after.png').read_bytes())
        assert req('/evidence/'+key+'/'+'0'*64)[0]==404
        version=re.search(r'name="question_version" value="([0-9a-f]+)"',html)[1]
        old=dict(id=key,source='user',who='user',time='2026-12-06T12:00:00+00:00',evidence=str(run/'grid.png'),label='Leave both missions open')
        assert not retrain.labelled.persist(review,old,root/'old-import') and retrain.admission(review,old) is None
        assert not (root/'old-import').exists()
        original=md.read_bytes(); md.write_text(original.decode('utf-8'),encoding='utf-16')
        try:
            code,_,blocked=req('/?id='+key); assert code==200 and md.name in blocked and '<form' not in blocked
            assert req('/?id='+other)[0]==200 and 'Inspect this choice?' in req('/?id='+other)[2]
            assert req('/save',dict(id=key,token=h.token,name='Not a card'))[0]==400
            assert not retrain.labelled.persist(review,old,root/'old-import') and retrain.admission(review,old) is None
            assert req(links[0][0])[0]==404
        finally: md.write_bytes(original)
        backup=md.rename(md.with_suffix('.md.bak')); explicit_backup=explicit.rename(explicit.with_suffix('.md.bak'))
        try:
            # An explicit decision has immutable prompt text. A legacy question does not.
            code,_,blocked=req('/?id='+key); assert code==200 and 'question summary is repaired' in blocked and '<form' not in blocked
            code,_,unrelated=req('/?id='+other); assert code==200 and 'Inspect this choice?' in unrelated and 'name="answer"' in unrelated
            before=(review/'labels.csv').read_bytes()
            assert req('/save',dict(id=key,token=h.token,name='Leave both missions open'))[0]==400
            assert not retrain.labelled.persist(review,old,root/'old-import') and retrain.admission(review,old) is None
            try: ask_user.ask(run,['2,6'],card=True,review=review)
            except ValueError: pass
            else: raise AssertionError('Recollection must not replace a missing legacy decision with a name prompt.')
            assert not md.exists() and (review/'labels.csv').read_bytes()==before
        finally: backup.rename(md); explicit_backup.rename(explicit)
        form=dict(id=key,token=h.token,view='unanswered',question_version=version,answer='Leave them open.',remarks='Private <note>')
        assert req('/save',dict(form,answer='  '))[0]==400 and req('/save',dict(form,question_version='stale'))[0]==400
        assert req('/save',dict(form,source='user-chat'))[0]==400
        code,location,_=req('/save',form); assert code==303 and 'view=unanswered' in location
        pending=req('/')[2]; assert key not in pending and other in pending and 'Unanswered (1)' in pending
        row=q.sheet(review)[key]; assert row['answer']==form['answer'] and not row['label']
        for view in ('answered','all'):
            html=req('/?id='+key+'&view='+view)[2]
            assert 'Answered <time>'+row['time']+'</time>' in html and '>Leave them open.</textarea>' in html and 'Private &lt;note&gt;' in html
        assert other not in req('/?view=answered')[2] and req('/?id='+key+'&view=unanswered')[0]==404
        assert req('/save',dict(form,view='answered',answer='Use neither.',remarks='Revised.'))[0]==303
        new=q.sheet(review)[key]; assert new['answer']=='Use neither.' and new['remarks']=='Revised.' and new['time']!=row['time']
        assert not retrain.labelled.persist(review,new,root/'labelled') and retrain.admission(review,new) is None
        html=req('/?id='+other)[2]; assert 'Inspect this choice?' in html and 'name="answer"' in html
        # Existing versions hashed the prompt with either LF or CRLF. No new save is necessary.
        from hashlib import sha256
        prompt='Guild material: 30,208 EXP.\n\n'+question
        summary=md.read_text(encoding='utf-8')
        for ending,stored in [('\r\n','\n'),('\n','\r\n'),('\n','\r')]:
            md.write_bytes(summary.replace('\n',ending).encode())
            prior=dict(new,evidence=sha256(prompt.replace('\n',stored).encode()).hexdigest())
            q.change(review,lambda rows: rows.update({key:prior})); before=(review/'labels.csv').read_bytes()
            code,_,html=req('/?id='+key+'&view=answered')
            assert code==200 and '>Use neither.</textarea>' in html and '>Revised.</textarea>' in html
            assert key not in req('/?view=unanswered')[2] and (review/'labels.csv').read_bytes()==before
        # Changing the prompt at the same legacy ID invalidates the old decision.
        md.write_text(md.read_text(encoding='utf-8').replace(question,'Different question?'),encoding='utf-8')
        html=req('/?id='+key)[2]; assert 'Different question?' in html and 'Use neither.' not in html and 'Unanswered (2)' in html
        assert req('/save',form)[0]==400
    finally: h.shutdown(); t.join(); h.server_close()
    print('PASS: unanswered, answered and all views, top/bottom navigation, decision edits and private answers.')


def exercise(root):
    review=root/'review'; run=root/'archive'/'battle'; run.mkdir(parents=True)
    (run/'ref.png').write_bytes((f.ARCHIVE/'celestial-local-20261204-0919/t2/ref.png').read_bytes())
    md,ids=ask_user.ask(run,['1,0','2,2'],review=review); key=ids[0]
    assert all(k in md.read_text() for k in ids) and len(q.sheet(review))==2
    assert key in ui.page(review,key,'token') and 'x="180" y="1240"' in ui.page(review,key,'token')
    assert all(ui.STATE_HINTS[s] in ui.page(review,key,'token') for s in q.STATES)
    required={'briar','thorn','shield','curse','shocked','iced','frozen','hurricane','burning','hidden','monochrome','elf_mark',
              'disaster_mark','no_solvable','edge_no_clear','puzzle_outline','go','end','disguised'}
    assert required<=set(q.STATES) and set(ui.STATE_HINTS)==set(q.STATES)
    # The original four-column CSV still loads. No handling value is implicit.
    with (review/'labels.csv').open('w',newline='') as out:
        w=csv.DictWriter(out,fieldnames=q.FIELDS[:4]); w.writeheader(); w.writerows({'id':k} for k in ids)
    def check_handling(html,expected=None):
        menu=html.split('name="handling">',1)[1].split('</select>',1)[0]
        assert re.findall(r'<option value="([^"]*)"',menu)==['',*q.HANDLING]
        assert re.findall(r'<option value="([^"]*)" selected',menu)==([expected] if expected else [])
    check_handling(ui.page(review,key,'token'))
    for handling in q.HANDLING:
        q.human_label(review,ids[1],dict(base='fire',state='normal',handling=handling))
        assert q.sheet(review)[ids[1]]['handling']==handling
        old=ui.page(review,ids[1],'token'); check_handling(old,handling)
        assert 'name="state" value="normal" checked' in old
    # An old custom answer now has a named checkbox. A missing, unlabelled or automatic crop is not an example.
    q.human_label(review,ids[1],dict(base='fire',state='curse',handling='unknown'))
    def curse_choice(): return ui.page(review,ids[1],'token').split('value="curse" checked>',1)[1].split('</label>',1)[0]
    assert f'/image/{ids[1]}/crop' in curse_choice()
    crop=review/'items'/ids[1]/'crop.png'; original=crop.read_bytes(); crop.unlink()
    try: assert 'No example yet' in curse_choice() and '<img' not in curse_choice()
    finally: crop.write_bytes(original)
    q.human_label(review,ids[1],dict(base='fire',state='normal',handling='unknown'))
    def files(): return {p.relative_to(root).as_posix():f.digest(p) for p in root.rglob('*') if p.is_file()}
    before=files()
    h=ui.server(0,review,root/'archive'); t=Thread(target=lambda: h.serve_forever(poll_interval=0.01),daemon=True); t.start()
    def req(method,path,data=None,headers=None):
        c=HTTPConnection('127.0.0.1',h.server_port,timeout=HTTP_TIMEOUT); c.request(method,path,data,headers or {}); resp=c.getresponse(); result=resp.status,resp.read(); c.close(); return result
    form=dict(id=key,base='light',state=['new','briar','thorn'],new_state='test-only halo',handling='do not touch',remarks='Test only: <sample>')
    compound='briar;thorn;test-only halo'
    typ={'Content-Type':'application/x-www-form-urlencoded'}
    try:
        assert h.server_address[0]=='127.0.0.1'
        status,html=req('GET','/?id='+key); assert status==200
        choices=re.findall(rb'<input type="checkbox" name="state" value="(\w+)"[^>]*>(.*?)</label>',html)
        assert [s.decode() for s,_ in choices]==list(q.STATES)
        for s,choice in choices:
            url=re.search(rb'<img[^>]* src="([^"]+)"',choice)
            path=ui.ARCHIVED_EXAMPLES/(s.decode()+'.png')
            if s==b'normal': assert url[1].decode()==f'/image/{ids[1]}/crop'  # Local human label.
            elif path.is_file(): assert url[1].decode()=='/example/archive/'+s.decode()
            else: assert url is None and b'No example yet' in choice; continue
            code,png=req('GET',url[1].decode()); assert code==200 and png.startswith(b'\x89PNG')
            if s!=b'normal': assert png==path.read_bytes()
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
        assert post(dict(form,state=list(q.STATES)))==303  # Every checkbox fits in one POST.
        assert q.sheet(review)[key]['state']==';'.join((*q.STATES[1:-1],form['new_state']))  # 'normal' means no state: dropped with the others
        assert post(form)==303
        html=req('GET','/?id='+key)[1].decode(); check_handling(html,'do not touch')
        assert '<option value="light" selected' in html and '>Test only: &lt;sample&gt;</textarea>' in html
        assert 'No items in this view' in req('GET','/')[1].decode()
        assert re.findall(r'name="state" value="(\w+)" checked',html)==['briar','thorn','new']
        assert 'name="new_state" maxlength="80" value="test-only halo"' in html
    finally: h.shutdown(); t.join(); h.server_close()
    after=files(); assert after.keys()==before.keys() and {k for k in before if before[k]!=after[k]}=={'review/labels.csv'}
    assert not (root/'labelled').exists(), 'HTTP Save must not publish any file.'
    # Publication is a separate offline operation, including unsupported human states.
    assert retrain.labelled.persist(review,q.sheet(review)[key],root/'labelled')
    public=ui.catalogue(root/'labelled'); [saved]=public.values()
    assert (saved['source'],saved['type'],saved['state'],saved['handling'])==(retrain.labelled.RUNE_PAGE,'light',compound,'do not touch')
    assert form['remarks'] not in (root/'labelled/labels.csv').read_text(encoding='utf-8')
    # Work order 86: the new state name 'test-only halo' is no plain identifier, so the answer is HELD: stored (the row above), but never an example, never a training row.
    assert ui.page(review,key,'token').count('/example/verified/'+saved['sample'])==0
    assert list(retrain.labelled.training(root/'labelled','cells'))==[]
    assert ui.example_bytes(review,'verified',saved['sample'])==(root/'labelled'/saved['crop']).read_bytes()
    assert (root/'labelled'/saved['crop']).is_file() and 'portable dataset: 1.' in ui.page(review,key,'token')
    row=q.sheet(review)[key]; assert row['who']=='user' and row['time'] and row['state']==compound and row['label']=='light:'+compound and row['remarks']==form['remarks']
    assert retrain.admission(review,row) is None and '&lt;sample&gt;' in ui.page(review,key,'token')   # work order 86: a held answer is not admitted to the fit
    try: q.human_label(review,key,dict(base='light',state='normal',handling='unknown'),'user-chat')
    except ValueError: pass
    else: raise AssertionError('Chat must not write a user answer.')
    assert ask_user.ask(run,['1,0','2,2'],review=review)[1]==ids and q.sheet(review)[key]==row
    card=root/'archive'/'cards'; card.mkdir(); (card/'grid.png').write_bytes((f.ARCHIVE/'cards2-20261204-0316/d01-before.png').read_bytes())
    (card/'detail.png').write_bytes((f.ARCHIVE/'cards2-20261204-0316/d01-after.png').read_bytes())
    with patch.object(ask_user.screen,'engine',return_value=None),patch.object(ask_user,'label_detail',return_value={'ocr_name':'A <card>'}):
        _,[ck]=ask_user.ask(card,['0,0'],card=True,detail='detail.png',slot=1,review=review)
    html=ui.page(review,ck,'token'); assert 'A &lt;card&gt;' in html and 'dismantle' not in html and 'x="58" y="494"' in html
    q.human_label(review,ck,dict(name='Test portrait',remarks='Edited OCR')); assert retrain.admission(review,q.sheet(review)[ck])[1]['label']=='Test portrait'
    print('PASS: questions, coordinates, escaped labels, image routes, loopback-only writes, CSV preservation, new states and page-only answers.')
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
    with tempfile.TemporaryDirectory() as tmp: decision_forms(Path(tmp))
    with tempfile.TemporaryDirectory() as tmp: example_regressions(Path(tmp))
    archive_examples(); extra_examples()
    with tempfile.TemporaryDirectory() as tmp: exercise(Path(tmp))
