"""Prepare a question from a saved screen and exit. Does not operate the phone."""
import argparse
from pathlib import Path
import re
from hashlib import sha256

from build_portrait_dataset import ARCHIVE, center, label_detail, portrait, screen
from feedback import local, record
from review_queue import CARD_PROMPT, RUNE_PROMPT, REVIEW, register, sheet
from rune_data import cells, digest, frame


def ask(run, coords, *, card=False, image=None, detail=None, slot='', center_y=None, layout='detail', review=REVIEW, question=None, deferred=False):
    run=run.resolve()
    if not coords or len(set(coords))!=len(coords) or (card and len(coords)!=1): raise ValueError('Specify distinct cells or one card.')
    image=local(run,image or ('grid.png' if card else 'ref.png')); h=digest(image)
    im=screen.read_frame(image) if card else frame(image,True); files={'grid' if card else 'pre':str(image)}
    origin=run.relative_to(ARCHIVE).parts[0] if run!=ARCHIVE and run.is_relative_to(ARCHIVE) else run.name
    base=dict(run=origin,frame=h,flags=['ask-user'],files=files,auto=None)
    if deferred:
        base['flags'].append('batch')
    if question is not None:
        if len(coords)!=1 or not question.strip() or len(question)>3000: raise ValueError('Use one cell and a nonempty question of up to 3,000 characters.')
        base['question']=question.strip()
    if card:
        base.update(kind='portraits',ocr=None,slot=str(slot or ''))
        if detail:
            d=local(run,detail); files['detail']=str(d); base['detail_hash']=digest(d)
            if not deferred:  # A pending batch already rejected the OCR identity. Do not prefill that name.
                try: base['ocr']=label_detail(screen.engine(),screen.read_frame(d),layout)['ocr_name']
                except ValueError: pass  # The user can still name an unreadable portrait.
    else:
        base.update(kind='cells',file_hashes={'pre':h}); crops=list(cells(im))
    keys=[]
    for xy in coords:
        if not re.fullmatch(r'[0-5],[0-6]',xy): raise ValueError('Use zero-based column,row.')
        x,y=map(int,xy.split(',')); info=dict(base,col=x,row=y)
        if card: crop=portrait(im,x,y,center_y); info['center_y']=center(x,y,center_y)[1]
        else:
            if y>4: raise ValueError('Rune rows are 0..4.')
            crop=crops[6*y+x]
        keys.append(record(review,crop,info))
    fol=review/'questions'; fol.mkdir(exist_ok=True)
    summary=fol/('question-'+sha256(' '.join(keys).encode()).hexdigest()[:24]+'.md')
    if question is None and not summary.exists() and set(keys).intersection(sheet(review)):
        raise ValueError('Restore the original question summary before collecting this item again.')
    lines=['# Recognition question','',('Review this slot with the batch.' if deferred else 'Stop input until the user answers.'),'',f'[Full screen]({image.as_uri()})','']
    for xy,key in zip(coords,keys):
        lines+= [f'- {xy}: [crop](../items/{key}/crop.png) | [highlighted screen](http://127.0.0.1:8765/?id={key}). '+
                  (base.get('question') or (CARD_PROMPT if card else RUNE_PROMPT))]
    if not summary.exists(): summary.write_text('\n'.join(lines)+'\n',encoding='utf-8')
    register(review,keys)
    return summary,keys


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('run',type=Path); p.add_argument('cells',nargs='*'); p.add_argument('--card',metavar='COL,ROW'); p.add_argument('--image'); p.add_argument('--detail'); p.add_argument('--slot'); p.add_argument('--center-y',type=int); p.add_argument('--layout',choices=('popup','detail'),default='detail'); p.add_argument('--question',help='Ask for a free-text decision, not a recognition label.'); a=p.parse_args()
    if bool(a.card)==bool(a.cells): p.error('Specify CELL... or --card COL,ROW.')
    if not a.card and (a.detail or a.slot or a.center_y is not None): p.error('Card options require --card.')
    print(ask(a.run,[a.card] if a.card else a.cells,card=bool(a.card),image=a.image,detail=a.detail,slot=a.slot,center_y=a.center_y,layout=a.layout,question=a.question)[0])
