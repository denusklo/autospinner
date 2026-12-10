"""Historical tests for the experimental identity reader, not the active drag gate."""
import os
from dataclasses import replace
from pathlib import Path
from time import perf_counter

import cv2
import numpy as np
import drag
import rune_gate as gate

ARCHIVE=Path(os.environ.get('TOS_SHOTS') or Path(__file__).resolve().parents[4]/'phone/screenshots')
LOCK=ARCHIVE/'celestial-20261204-0735'
GOLD=ARCHIVE/'gold-20261203-134922'
PZ=ARCHIVE/'enota4-20261203-001504'


def tile(im,c,r):
    s=im.shape[1]//6
    return im[r*s:(r+1)*s,c*s:(c+1)*s]


def calibration(a,b,expected):
    t=perf_counter(); ref,live=(drag.read_board(p,archive=True) for p in (a,b))
    left,right=gate.read(ref),gate.read(live)
    bad=gate.differences(left,right)
    assert bool(bad) is (not expected), (a,b,bad)
    ds=[float(np.abs(x.coarse-y.coarse).mean()) for x,y in zip(left,right)]
    print(f'{a.parent.name}/{a.name} vs {b.name}: reject={len(bad)}, MAE max={max(ds):.3f}, over 21={sum(v>21 for v in ds)}, '+
          f'distance max={max(x.distance for x in left+right):.3f}, margin min={min(x.margin for x in left+right):.3f}, offline pair {perf_counter()-t:.3f} s')
    if any(v>21 for v in ds): print(f'  minimum above limit: {min(v for v in ds if v>21):.3f}')
    return ref,live,left,right


def review_regressions():
    arena=ARCHIVE/'arena-run-20261203-193524'
    # Independently reproduce the template from the original verified Wood, not the test Water.
    original=tile(drag.read_board(ARCHIVE/'arena-run-20261203-192938/fire-full.png',True),5,1)
    assert np.array_equal(cv2.resize(original,(24,24),interpolation=cv2.INTER_AREA)[6:18,6:18].min(axis=2),gate.WEATHER_TEMPLATE)
    for battle,x,y in [('b3',4,0),('b4',5,2),('b5',4,4)]:
        readings=gate.read(drag.read_board(arena/battle/'fire-ref.png',True))
        assert all(r.weathered is (i==6*y+x) for i,r in enumerate(readings))
    p=arena/'b4/fire-ref.png'; frame=cv2.imread(str(p)); ref=drag.board(frame)
    shock=tile(cv2.resize(drag.read_board(GOLD/'boss.png',True),(540,450),interpolation=cv2.INTER_AREA),1,1)
    tile(ref,1,0)[:]=shock; tile(ref,3,0)[:]=shock
    live=frame.copy(); tile(drag.board(live),2,0)[:]=tile(ref,5,2)
    a,b=gate.read(ref),gate.read(drag.board(live))
    assert [a[i].label for i in (1,2,3)]==['heart:shocked','water:normal','heart:shocked'] and b[2].label==a[2].label
    mae=np.abs(a[2].coarse-b[2].coarse).mean()
    assert a[2].weathered is False and b[2].weathered is True and mae<21
    assert gate.differences(a,a)==gate.differences(b,b)==[]
    assert gate.differences(a,b)==gate.differences(b,a)==[(2,0)]
    # Even without mark evidence, two neighbors cannot mask the quiet central tiles.
    quiet=b.copy(); quiet[2]=replace(b[2],weather_score=a[2].weather_score)
    assert gate.differences(a,quiet)==[(2,0)]
    # Keep the mark veto independent of the secondary quiet-center check, class, and mask.
    for masked in (False,True):
        source=a.copy(); source[1]=source[3]=a[2]  # Isolate this test from the board-wide veto.
        source[2]=replace(a[2],label='water:locked' if not masked else None,readable_base=None if masked else 'water')
        mask=[(2,0)] if masked else []
        assert not gate.differences(source,source,mask)
        for score in (.75,b[2].weather_score):
            changed=source.copy(); changed[2]=replace(source[2],weather_score=score)
            assert gate.differences(source,changed,mask)==[(2,0)]
    print(f'  two shocks, one weathered Water: mark {a[2].weather_score:.3f} -> {b[2].weather_score:.3f}, MAE {mae:.3f}; identity comparison refused both ways.')
    pre,post=[cv2.resize(cv2.imread(str(PZ/n)),(540,1170),interpolation=cv2.INTER_AREA) for n in ('pz.png','after-pz.png')]
    a,b=gate.read(drag.board(pre)),gate.read(drag.board(post))
    assert all(x.readable_base and y.readable_base for x,y in zip(a,b))
    assert sum(x.readable_base!=y.readable_base for x,y in zip(a,b))==18
    assert b[12].readable_base=='water' and b[12].label is None
    assert gate.layout_changed(a,b,()) and not gate.layout_changed(b,b,())
    unreadable=b.copy(); unreadable[12]=replace(b[12],readable_base=None)
    assert not gate.layout_changed(a,unreadable,()) and gate.layout_changed(a,unreadable,[(0,2)])
    print('  after-pz: 30 readable bases, 18 changes, one uncertain overlay.')


def board_limit_regressions():
    arena=ARCHIVE/'arena-run-20261203-193524/b4/fire-ref.png'
    stamina=ARCHIVE/'stamina2-20261203-230904'
    frame=cv2.imread(str(arena)); pool=drag.read_board(stamina/'w3b1-ref.png',True)
    def half(path): return cv2.resize(drag.read_board(path,True),(540,450),interpolation=cv2.INTER_AREA)
    shock=tile(half(GOLD/'boss.png'),1,1)
    fog=tile(half(ARCHIVE/'enota9-20261203-114650/boss.png'),3,2)
    freeze=tile(half(stamina/'boss1a-ref.png'),1,0)
    def compose(*tiles):
        f=frame.copy()
        for x,y,t in tiles: tile(drag.board(f),x,y)[:]=t
        return f
    # Exact reviewer case: one skull in the lower right, between two nonadjacent shocks.
    edges=((1,2,shock),(3,2,shock))
    plain=compose(*edges,(2,2,tile(pool,5,0))); skull=compose(*edges,(2,2,tile(pool,0,2)))
    a,b=[gate.read(drag.board(v)) for v in (plain,skull)]; diff=np.abs(a[14].coarse-b[14].coarse)
    assert a[14].label==b[14].label=='dark:normal' and round(diff.mean(),3)==19.796
    assert diff[2:4,2:4].max()==6 and diff.max()==124
    assert gate.uncertain_cells(a,b)==[(1,2),(3,2)]
    assert gate.differences(a,b)==gate.differences(b,a)==[(2,2)]
    print('  Dark skull gain/loss: MAE 19.796, center 6, outer tile 124; identity comparison refused both ways.')
    # Identical frames: per-cell checks alone would permit the drag. All effects are off-path.
    for tiles,mask,reason in [
        (((4,3,shock),(5,3,shock)),(), 'adjacent'),
        (((4,0,fog),(4,1,freeze)),((4,0),(4,1)), 'adjacent'),
        (((0,0,shock),(5,0,fog),(3,4,freeze)),((5,0),(3,4)), 'maximum 2'),
        (((5,0,freeze),(0,1,fog)),((5,0),(0,1)), ''),  # No wrap between rows.
        (((3,3,shock),(4,4,freeze)),((4,4),), ''),  # A diagonal pair does not share an edge.
    ]:
        image=compose(*tiles); r=gate.read(drag.board(image)); cells=[(x,y) for x,y,_ in tiles]
        assert gate.uncertain_cells(r,r)==cells
        bad=gate.differences(r,r,mask)
        assert bad==(cells if reason else []), (bad,reason)
        assert reason in gate.refusal_details(r,r,bad)
    # A readable base with an uncertain overlay also counts. Use the union, not matched labels.
    q=gate.read(drag.board(frame)); a=q.copy(); b=q.copy()
    a[0]=replace(q[0],label='heart:frozen'); b[1]=replace(q[1],label=None)
    assert 'adjacent' in gate.refusal_details(a,b,gate.differences(a,b))
    a[4]=replace(q[4],label='heart:shocked')
    assert 'maximum 2' in gate.refusal_details(b,a,gate.differences(b,a))
    print('  board veto: adjacent row/column and three separated effects refused; diagonal and row-boundary controls passed.')


def main():
    raw=LOCK/'drag-gate-1796342026980295000.raw'
    ref,live,left,right=calibration(LOCK/'locks-ref.png',raw,True)
    expected=[{'w':'water','f':'fire','g':'wood','l':'light','d':'dark','h':'heart'}[t]+':locked'
              for t in (LOCK/'locks.txt').read_text().split()]
    assert [q.label for q in left]==[q.label for q in right]==expected
    assert not gate.layout_changed(left,right,())
    _,_,a,b=calibration(GOLD/'boss.png',GOLD/'drag-gate.png',True)
    assert a[7].label==b[7].label=='heart:shocked' and sum(np.any(x.coarse!=y.coarse) for x,y in zip(a,b))==8
    calibration(PZ/'pz.png',PZ/'drag-gate.png',True)
    _,_,_,after=calibration(PZ/'pz.png',PZ/'after-pz.png',False)
    # Uncertain overlay on readable Water is not an unreadable-type exception.
    assert after[12].label is None and after[12].readable_base=='water'
    assert (0,2) in gate.differences(after,after,[(0,2)])
    # One replaced cell, then a true two-cell swap. Neither may pass, even when explicitly listed.
    replaced=live.copy(); tile(replaced,0,0)[:]=tile(live,1,0); rr=gate.read(replaced)
    assert gate.differences(left,rr)==[(0,0)] and gate.differences(left,rr,[(0,0)])==[(0,0)]
    swapped=replaced.copy(); tile(swapped,1,0)[:]=tile(live,0,0)
    assert gate.differences(left,gate.read(swapped))==[(0,0),(1,0)]
    # Same base, different verified overlay, inside the coarse limit: identity alone must refuse.
    enhanced=drag.read_board(ARCHIVE/'soul-20261203-130721/u1-ref.png',True)
    lost=ref.copy(); tile(lost,1,2)[:]=cv2.resize(tile(enhanced,1,0),(90,90),interpolation=cv2.INTER_AREA)
    rl=gate.read(lost); diff=np.abs(left[13].coarse-rl[13].coarse).mean()
    assert rl[13].label=='heart:enhanced' and diff<21 and gate.differences(left,rl)==[(1,2)]
    assert gate.differences(rl,left)==[(1,2)]
    print(f'  locked vs enhanced Heart: MAE {diff:.3f}; identity rejects both directions.')
    # Same recognized locked Heart, but outside the independent color bound.
    bright=ref.copy(); p=tile(bright,2,4); p[:]=np.clip(p.astype(float)+30,0,255)
    rb=gate.read(bright); diff=np.abs(left[26].coarse-rb[26].coarse).mean()
    assert rb[26].label==left[26].label and diff>21 and gate.differences(left,rb)==[(2,4)]
    print(f'  same label, shifted color: MAE {diff:.3f}; coarse limit rejects.')
    board_limit_regressions(); review_regressions()
    print('PASS: offline experimental reader only. No dispatch tests.')


if __name__=='__main__': main()
