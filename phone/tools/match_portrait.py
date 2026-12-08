"""Match one interior portrait crop. A suggestion cannot identify an approved inventory copy."""
import argparse
import json
import math
from pathlib import Path
import sys

import cv2
import numpy as np
from build_portrait_dataset import DATA, HALF, portrait, screen
from train_cell_classifier import features
from model_store import portrait_rows

# Fixed before evaluation on the archived queries. This is an L2 distance, not a probability.
THRESHOLD=.45


def vector(im):
    if im is None or im.shape!=(2*HALF,2*HALF,3): raise ValueError('Use the 116x116 interior portrait crop, not a full grid.')
    return features(im)


def gallery(data=DATA):
    out=[]
    for path in sorted(data.glob('*/manifest.json')):
        for r in json.loads(path.read_text(encoding='utf-8')):
            im=cv2.imread(str(path.parent/r['crop'])); out.append(dict(r,vector=vector(im)))
    return out


def advisory_gallery(data=DATA):
    rows=portrait_rows(data)
    return gallery(data) if rows is None else rows


def nearest(q, candidates, threshold=THRESHOLD):
    if not math.isfinite(threshold) or threshold<0: raise ValueError('Use a finite nonnegative threshold.')
    ranked=sorted(((float(np.linalg.norm(q-r['vector'])),r['name']) for r in candidates if r['gallery']),key=lambda p:p[0])
    if not ranked: return 'unknown',None
    d,label=ranked[0]
    if d>threshold or any(abs(dd-d)<1e-9 and l!=label for dd,l in ranked): return 'unknown',d
    return label,d


def _help(topic):
    import sys
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8', errors='replace')
    return (Path(__file__).resolve().parents[2]/'.agents/skills/tos-phone-tour/scripts/help'/f'{topic}.txt').read_text(encoding='utf-8')


def main():
    p=argparse.ArgumentParser(epilog=_help('backpack'), formatter_class=argparse.RawDescriptionHelpFormatter, description=__doc__); p.add_argument('image',type=Path)
    p.add_argument('--cell',nargs=2,type=int,metavar=('COL','ROW'),help='Extract the interior from a full grid.')
    p.add_argument('--center-y',type=int,help='Observed vertical center after scrolling, in full-size pixels.')
    p.add_argument('--threshold',type=float,default=THRESHOLD); a=p.parse_args()
    if a.center_y is not None and a.cell is None: p.error('--center-y requires --cell.')
    im=screen.read_frame(a.image)
    if a.cell is not None: im=portrait(im,*a.cell,a.center_y)
    label,d=nearest(vector(im),advisory_gallery(),a.threshold)
    print(json.dumps(dict(label=label,distance=d,threshold=a.threshold),ensure_ascii=False))


if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8'); main()
