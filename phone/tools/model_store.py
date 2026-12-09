"""Shared storage for offline advisory models. No device or solver dependencies."""
import os
from hashlib import sha256
import json
from pathlib import Path
import re

import numpy as np

DATASETS=Path(os.environ['TOS_CELLS_DATA']).parent if os.environ.get('TOS_CELLS_DATA') else Path(__file__).resolve().parents[1]/'datasets'   # a builder worktree reads the main folder's data (TOS_CELLS_DATA)


def sha(data): return sha256(data).hexdigest()


def active(data):
    pointer=data/'models/ACTIVE'
    if not pointer.exists():
        if any(pointer.parent.glob('v[0-9]*')): raise ValueError('Missing active advisory model pointer.')
        return None
    version=pointer.read_text(encoding='ascii').strip()
    if not re.fullmatch(r'v[1-9]\d*',version): raise ValueError('Invalid advisory model pointer.')
    folder=pointer.parent/version
    check(folder)
    return folder


def check(folder):
    sums=json.loads((folder/'hashes.json').read_bytes())
    for name in ('model.npz','rows.json','scores.json'):
        if sha((folder/name).read_bytes())!=sums[name]: raise ValueError(f'Model file changed: {folder/name}')


def rune_path(data):
    folder=active(data)
    return folder/'model.npz' if folder else data/'model.npz'


def portrait_rows(data):
    folder=active(data)
    if not folder: return None
    rows=json.loads((folder/'rows.json').read_bytes())
    with np.load(folder/'model.npz',allow_pickle=False) as m:
        return [dict(r,name=r['label'],gallery=True,vector=v) for r,v in zip(rows,m['x'],strict=True)]
