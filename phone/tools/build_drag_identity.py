"""Build fixed, local gate signatures. No model from shadow training enters the drag workflow."""
from pathlib import Path
import sys

import cv2
import numpy as np
from build_cell_dataset import ARCHIVE, BASE, PAIRS, board_tokens, label

SCRIPTS=Path(__file__).resolve().parents[2]/'.agents/skills/tos-phone-tour/scripts'
sys.path.insert(0,str(SCRIPTS))
from rune_gate import descriptor


def cells(path):
    image=cv2.imread(str(path))
    if image is None or image.shape!=(2340,1080,3): raise ValueError(f'Invalid source frame: {path}')
    return (c for row in np.vsplit(image[1240:2140,:],5) for c in np.hsplit(row,6))


def main(out):
    signatures=[]; names=[]
    def add(cell, base, variant):
        # Store the baseline feature vector and a spatial color descriptor, not source images.
        signatures.append(descriptor(cell)[0])
        names.append(base+':'+variant)
    for run, stem, board, bright in PAIRS:
        for k,(c,t) in enumerate(zip(cells(ARCHIVE/run/(stem+'.png')),board_tokens(ARCHIVE/run/(board+'.txt')))):
            add(c,*label(run,t,(k%6,k//6) in bright))
    # Different capture than either member of the lock calibration pair. No change of HP/CD/board after refusal.
    folder=ARCHIVE/'celestial-20261204-0735'
    for c,t in zip(cells(folder/'locks-post.png'),board_tokens(folder/'locks.txt')): add(c,BASE[t],'locked')
    fire=ARCHIVE/'arena-run-20261203-192938'; c=list(cells(fire/'fire-full.png'))
    add(c[11],'wood','weathered'); add(c[12],'fire','enhanced')  # actions.log, 19:30:48
    with out.open('xb') as f: np.savez_compressed(f,version=1,x=signatures,labels=names)
    print(f'{len(names)} fixed signatures: {out}')


if __name__=='__main__':
    if len(sys.argv)!=2: sys.exit('Usage: build_drag_identity.py NEW_OUTPUT.npz')
    main(Path(sys.argv[1]))
