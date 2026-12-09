"""Build a local portrait gallery from recorded grid/detail pairs. Never operate a device."""
import os
import argparse
from copy import copy
import csv
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
import tempfile
import unicodedata

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
DATA = (Path(os.environ['TOS_CELLS_DATA']).parent if os.environ.get('TOS_CELLS_DATA') else ROOT/'phone/datasets')/'portraits'
ARCHIVE = Path(os.environ.get('TOS_SHOTS') or ROOT/'phone/screenshots')
sys.path.insert(0,str(ROOT/'.agents/skills/tos-phone-tour/scripts'))
import screen
import layout
from ocr import corrected, normalize

GRID = layout.load().geometry['inventory_grid']   # layouts/CURRENT/geometry.json
CENTERS = tuple(GRID['centers_x'])
HALF = GRID['half']  # Interior art only. Exclude neighboring cards, borders and the level strip.


def center(col, row, y=None):
    if not (0 <= col < 5 and 0 <= row <= 6): raise ValueError('Expected a visible column 0..4 and row 0..6.')
    y = GRID['first_row_y']+GRID['row_step']*row if y is None else y
    if not GRID['visible_y'][0]+HALF <= y <= GRID['visible_y'][1]-HALF: raise ValueError('The portrait is clipped or outside the inventory grid.')
    return CENTERS[col],y


def portrait(im, col, row, y=None):
    if im.shape != (2340,1080,3): raise ValueError('Use the full 1080x2340 grid, not a preview.')
    x,y = center(col,row,y)
    return im[y-HALF:y+HALF,x-HALF:x+HALF].copy()


def inventory_slot(value):
    slot=str(value or '')
    if not re.fullmatch(r'[1-9][0-9]{0,5}',slot): raise ValueError('Supply a verified inventory slot (positive integer).')
    return slot


def same_pass(run,grid,detail):
    grid,detail=Path(grid).resolve(),Path(detail).resolve()
    return grid!=detail and (grid.parent==detail.parent or any(p.name==run and detail.is_relative_to(p) for p in grid.parents))


def detail_ocr(reader,path,layout):
    # Hash and decode the same bytes, not two reads of a file that can change.
    raw=path.read_bytes(); h=sha256(raw).hexdigest()
    im=cv2.imdecode(np.frombuffer(raw,np.uint8),cv2.IMREAD_COLOR) if raw else None
    if im is None: raise ValueError('Cannot decode the saved detail.')
    try: return h,label_detail(reader,im,layout)
    except ValueError as e: return h,dict(ocr_name=None,ocr_no=None,ocr_lv=None,ocr_error=str(e))


def unique(vals):
    vals=set(vals)
    return next(iter(vals)) if len(vals)==1 else None


def detail_rows(reader, image):
    # Keep weak and empty title boxes. Change the threshold only on a private reader wrapper.
    raw_reader=copy(reader); raw_reader.text_score=0
    result,_=raw_reader(image); rows=[]
    for quad,text,score in result or []:
        xs,ys=zip(*quad)
        rows.append((text.strip(),float(score),(min(xs)+max(xs))/2,(min(ys)+max(ys))/2))
    return rows


def footer_number(reader, footer):
    # RapidOCR removes low-score recognition results. Count detections without recognition first.
    boxes,_=reader(footer,use_cls=False,use_rec=False)
    if boxes is None or len(boxes)!=1: return None
    tokens=screen.rows(reader,footer)
    if len(tokens)!=1: return None
    t,s,x,y=tokens[0]; t=unicodedata.normalize('NFKC',t).strip()
    if s>=.70 and abs(x-footer.shape[1]/2)<=90 and 40<=y<=150 and re.fullmatch(r'[0-9]{1,6}',t): return int(t) or None
    return None


def label_detail(reader, im, layout, *, full_rows=None):
    if im.shape != (2340,1080,3): raise ValueError('Use the full detail image.')
    def region(x,y,X,Y,scale=1):
        area=im[y:Y,x:X]
        if scale!=1: area=cv2.resize(area,None,fx=scale,fy=scale,interpolation=cv2.INTER_CUBIC)
        return [(unicodedata.normalize('NFKC',t).strip(),x+a/scale,y+b/scale) for t,s,a,b in screen.rows(reader,area) if s>=.70]
    no = None
    if layout=='detail':
        full=detail_rows(reader,im) if full_rows is None else full_rows
        title=sorted((x,t,s) for t,s,x,y in full if 265<=x<=875 and 22<=y<=68)
        # A separate token can be a form suffix, including a digit, a Roman numeral or '+'.
        name=corrected(' '.join(t for _,t,_ in title)) if title and all(t and s>=.70 for _,t,s in title) else None
        keys={normalize(t) for t,s,_,_ in full if s>=.50}
        if '生命力' not in keys or not any('slv' in k for k in keys): raise ValueError('Not a recognized card detail screen.')
        # Keep the central number plate, not the two decorative side caps.
        footer=cv2.resize(im[2250:2338,430:650],None,fx=2,fy=2,interpolation=cv2.INTER_CUBIC)
        no=footer_number(reader,footer)
        level=unique(re.sub(r'\s','',t).upper() for t,s,x,y in full if s>=.7 and 100<x<320 and 835<y<910 and
                     re.fullmatch(r'(?:\d{1,3}\s*/\s*\d{1,3}|(?:\d{1,3}\s*)?MAX)',t,re.I))
        if level=='MAX':
            # Read the adjacent numeral. MAX alone is not a level of 1.
            lvbox=region(113,826,285,919,2)
            n=unique(t for t,x,_ in lvbox if x<216 and re.fullmatch(r'[1-9]\d{0,2}',t))
            if n and any(t.upper()=='MAX' for t,_,_ in lvbox): level=n+' MAX'
    elif layout=='popup':
        box=region(75,685,1000,1180)
        if not any(normalize(t) in ('分享','加入置顶','移除置顶') for t,x,y in box if 690<y<785):
            raise ValueError('Not a recognized backpack detail popup.')
        title=region(105,820,975,920)
        name=' '.join(t for t,_,_ in sorted(title,key=lambda a:a[1])) if title else None
        level=unique(m[1] for t,x,y in box if (480<x<620 and 960<y<1020) or (145<x<305 and 1110<y<1165)
                     if (m:=re.fullmatch(r'(?:Lv\.?\s*)?(\d{1,3})',t,re.I)))
        # This layout has no card number. Do not substitute a stat or a name containing digits.
    else: raise ValueError(f'Unknown detail layout: {layout}')
    return dict(ocr_name=name,ocr_no=no,ocr_lv=level)


def build(pass_id, pairs, reader, data=DATA):
    if not re.fullmatch('[a-zA-Z0-9][a-zA-Z0-9_-]{0,79}',pass_id): raise ValueError('Use a simple pass ID.')
    data.mkdir(parents=True,exist_ok=True); dest=data/pass_id
    if dest.exists(): raise ValueError(f'Pass already exists: {dest}')
    result=[]; seen=set()
    with tempfile.TemporaryDirectory(dir=data) as tmp:
        stage=Path(tmp)/'out'; stage.mkdir()
        for pair in pairs:
            grid,detail=Path(pair['grid']).resolve(),Path(pair['detail']).resolve()
            slot=inventory_slot(pair.get('slot')); col,row=int(pair['col']),int(pair['row']); y=int(pair['center_y']) if pair.get('center_y') else None
            x,y=center(col,row,y); ident=(str(grid),x,y)
            if ident in seen or grid==detail: raise ValueError('Duplicate cell or identical grid and detail path.')
            seen.add(ident); crop=portrait(screen.read_frame(grid),col,row,y); layout=pair.get('layout') or 'detail'
            dh,readings=detail_ocr(reader,detail,layout)
            excluded=bool(pair.get('test_only')) or not same_pass(pass_id,grid,detail)
            name=pair.get('verified_name') or None
            if name and not pair.get('source'): raise ValueError('Give the source of the verified name.')
            path=f'{len(result):04}.png'
            if not cv2.imwrite(str(stage/path),crop): raise OSError(path)
            result.append(dict(run=pass_id,grid=str(grid),detail=str(detail),col=col,row=row,center_y=y,crop=path,
                               crop_hash=sha256(crop.tobytes()).hexdigest(),layout=layout,**readings,
                               name=name,source=pair.get('source'),slot=slot,ocr_detail_hash=dh,test_only=excluded,
                               gallery=bool(name and readings['ocr_name'] and not excluded)))
        if not result: raise ValueError('Empty pass.')
        (stage/'manifest.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        stage.rename(dest)
    print(f'{pass_id}: {len(result)} pairs, {sum(r["gallery"] for r in result)} reviewed gallery entries.')
    return result


def _help(topic):
    import sys
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8', errors='replace')
    return (Path(__file__).resolve().parents[2]/'.agents/skills/tos-phone-tour/scripts/help'/f'{topic}.txt').read_text(encoding='utf-8')


def main():
    p=argparse.ArgumentParser(epilog=_help('backpack'), formatter_class=argparse.RawDescriptionHelpFormatter, description=__doc__); g=p.add_mutually_exclusive_group(required=True)
    g.add_argument('--archive',action='store_true'); g.add_argument('--pairs',type=Path,help='CSV with grid,detail,col,row,slot and optional layout,center_y,verified_name,source.')
    p.add_argument('--pass-id'); a=p.parse_args(); reader=screen.engine()
    if a.archive:
        if a.pass_id: p.error('The archive supplies its own pass IDs.')
        from portrait_archive import archive_pairs
        for run,pairs in archive_pairs(): build(run,pairs,reader)
    else:
        if not a.pass_id: p.error('--pairs requires --pass-id.')
        with a.pairs.open(encoding='utf-8-sig',newline='') as f: pairs=list(csv.DictReader(f))
        for r in pairs:
            for k in ('grid','detail'): r[k]=a.pairs.resolve().parent/r[k]
        build(a.pass_id,pairs,reader)


if __name__=='__main__': main()
