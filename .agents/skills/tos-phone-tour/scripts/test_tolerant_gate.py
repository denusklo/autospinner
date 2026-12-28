"""Offline calibration of the production pixel gate. No capture or physical input."""
import os
from pathlib import Path
import tempfile

import cv2
import numpy as np
import drag
from test_guards import touch_case

ARCHIVE = Path(os.environ.get('TOS_SHOTS') or Path(__file__).resolve().parents[4]/'phone/screenshots')


def load(path):
    return drag.read_board(path, archive=True)


def half(board):  # Simulation for full-size archives only. Never resize a live reference.
    return cv2.resize(board, (540,450), interpolation=cv2.INTER_AREA)


def measure(name, left, right, mask=()):
    counts = drag.patch_counts(left,right)
    # Independent, per-cell port of the recorder's local script. Check the grid axes too.
    s = left.shape[1]//6
    for y in range(5):
        for x in range(6):
            top,left_x = s*y+(s-90)//2, s*x+(s-90)//2
            cut = np.s_[top:top+90,left_x:left_x+90]
            assert counts[y,x] == (cv2.absdiff(left[cut],right[cut]).max(2)>60).sum()
    values = [counts[y,x]*100/8100 for y in range(5) for x in range(6) if (x,y) not in mask]
    bad = drag.changed_cells(left,right,mask)
    assert len(bad) == sum(v>25 for v in values)
    print(f'{name}: {len(bad)} over 25%, max {max(values):.3f}%, smallest over {min((v for v in values if v>25),default=0):.3f}%')
    return bad


def boundaries():
    for size in (90,180):
        a=np.full((5*size,6*size,3),150,np.uint8); a[-1,-1]=100
        b=a.copy(); k=(size-90)//2; patch=b[k:k+90,k:k+90]
        patch[:,:,1]=90  # Negative channel delta of exactly 60 does not count.
        assert not drag.changed_cells(a,b)
        patch[:22,:,1]=89; patch[22,:45,1]=89  # Exactly 2025 of 8100.
        assert drag.patch_counts(a,b)[0,0]==2025 and not drag.changed_cells(a,b)
        patch[22,45,1]=89
        assert drag.changed_cells(a,b)==drag.changed_cells(b,a)==[(0,0)]
        assert not drag.changed_cells(a,b,((0,0),))
        # Six adjacent off-path masks ignore only their own cells.
        b[:size]^=128; b[size:2*size,5*size:]^=128
        assert drag.changed_cells(a,b,tuple((x,0) for x in range(6)))==[(5,1)]
    print('Strict channel and area boundaries passed at both sizes.')


def main():
    boundaries()
    lock=ARCHIVE/'celestial-20261204-0735'; ref=lock/'locks-ref.png'; gate=lock/'drag-gate-1796342026980295000.raw'
    left,right=map(load,(ref,gate))
    assert not measure('Celestial fast locks',left,right)
    gold=ARCHIVE/'gold-20261203-134922'; pz=ARCHIVE/'enota4-20261203-001504'
    for label,transform in [('full',lambda a:a),('simulated fast',half)]:
        a,b=[transform(load(gold/n)) for n in ('boss.png','drag-gate.png')]
        assert measure('Gold '+label,a,b)==[(1,1)] and not measure('Gold masked '+label,a,b,((1,1),))
        a,b,c=[transform(load(pz/n)) for n in ('pz.png','drag-gate.png','after-pz.png')]
        assert not measure('Episode 4 unchanged '+label,a,b) and measure('Episode 4 changed '+label,a,c)
    local=ARCHIVE/'celestial-local-20261204-0919'
    for turn in ('t2','t3','w2','w3','w4s','w5','b1','b2short'):
        a,b,post=[load(local/turn/n) for n in ('ref.png','drag-gate.png','post.png')]
        mask=((3,1),(0,2)) if turn=='w3' else ()
        for mode,transform in [('full',lambda a:a),('simulated fast',half)]:
            assert not measure(turn+' pre '+mode,transform(a),transform(b),mask)
            assert measure(turn+' post '+mode,transform(a),transform(post),mask)
    assert not measure('t2 post vs t3 ref',load(local/'t2/post.png'),load(local/'t3/ref.png'))
    go=ARCHIVE/'celestial-go-20261204-0904'
    for n,t,same in [('w1t1','1796346435553594200',False),('w1t1r','1796346530128877200',True),
                     ('w1t2','1796346806411090500',True),('w1t2r','1796346932890468500',True)]:
        assert bool(measure(n+' actual fast',load(go/(n+'-ref.png')),load(go/('drag-gate-'+t+'.raw')))) != same
    # One changed rune in the original locked frame. Then swap the two positions.
    repl=left.copy(); repl[:90,:90]=left[:90,90:180]; swap=repl.copy(); swap[:90,90:180]=left[:90,:90]
    assert measure('one replacement',left,repl)==[(0,0)]
    assert measure('two-cell swap',left,swap)==[(0,0),(1,0)]
    # The archived Dark replacement barely exceeds the limit. A smaller corner change does not.
    pool=load(ARCHIVE/'stamina2-20261203-230904/w3b1-ref.png')
    marked=pool.copy(); marked[:90,450:540]=pool[180:270,:90]
    assert measure('Dark skull replacement',pool,marked)==[(5,0)]
    corner=pool.copy(); corner[75:90,525:540]^=128
    assert not measure('synthetic corner only',pool,corner)
    with tempfile.TemporaryDirectory() as td:
        run=Path(td); f=run/'ref.raw'; frame=cv2.imread(str(ref))
        def raw(): return cv2.cvtColor(frame,cv2.COLOR_BGR2RGB).tobytes()
        # All 30 runes of this board are locked, in six colours. Since work order 175 the gate knows that, and it takes no plan without the count of the locked runes that it clears (none).
        count=('[TOS] AVOID_CLEAR_RESULT=Wood:0 locked_cleared=0 attack_loss_percent=0 ok',)
        f.write_bytes(raw()); touch_case(f,run,0,archived_gate=gate.read_bytes(),solver_lines=count)
        touch_case(f,run,3,archived_gate=gate.read_bytes(),mode='shimmer-only',solver_lines=count)
        touch_case(f,run,1,archived_gate=gate.read_bytes(),age=2.90,compare_seconds=.11,solver_lines=count)
        for change in (repl,swap):
            drag.board(frame)[:]=change; touch_case(f,run,1,archived_gate=raw(),solver_lines=count)
        # The post frame differs from the planning reference, but not enough from the actual gate.
        drag.board(frame)[:]=left; cell=drag.board(frame)[:90,:90]
        cell[:20]^=128; actual_gate=raw(); cell[20:40]^=128
        assert drag.changed_cells(left,drag.board(frame))==[(0,0)]
        touch_case(f,run,3,archived_gate=actual_gate,archived_post=raw(),solver_lines=count)
    print('PASS: calibration, zero-packet refusals, age including comparison, and stable observation.')


if __name__=='__main__': main()
