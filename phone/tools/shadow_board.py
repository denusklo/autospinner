"""Classify a saved board. Write observations only, never a solver board or device command.

Each call adds one row to DATA/shadow.jsonl. A test and a replay add none (`offline`, issue #106). `--count` counts the rows, and says how many are of a replay or a test."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re

import cv2
import numpy as np
from build_cell_dataset import BASE, board_tokens
from rune_data import VARIANTS, cells, digest, explicit, frame, records
from train_cell_classifier import DATA, features
from model_store import rune_path


UNSCORED='unscored-overlay'
ORDINARY=('normal','enhanced')
# Issue #106: the markers of a test or an eval run, and of the fake phone. This is the rule of review_queue.sandbox_on (test_shadow_offline.py compares the two). It is written here again and not
# imported: each file that this program imports is a part of the keys of the test caches (subprocess_cache.local_deps), and review_queue.py changes often.
MARKERS=('TOS_EVAL_SANDBOX','TOS_FAKE_SESSION')


def offline(data):
    """True when this call is a test or a replay, and `data` is the real folder (DATA: the default, or the one that TOS_CELLS_DATA names): no row and no crop is written there. A test that gives a
    folder of its own gets its row."""
    return any(os.environ.get(name,'').strip() not in ('','0') for name in MARKERS) and data.resolve()==DATA.resolve()


def count(data=DATA, shots=None):
    """(rows of a kept picture, other rows) of shadow.jsonl. A live turn keeps its run folder below phone/screenshots. A replay or a test ran in a temporary folder, so its picture is not there:
    before issue #106 such rows went into the real file. Only the names of folder and picture are compared: the operator can take a picture again."""
    shots=Path(shots or os.environ.get('TOS_SHOTS') or data.resolve().parents[1]/'screenshots')
    if not shots.is_dir(): raise ValueError(f'No recordings at {shots}. Set TOS_SHOTS.')
    kept={(Path(folder).name,name) for folder,_,names in os.walk(shots) for name in names}
    rows=[json.loads(line) for line in (data/'shadow.jsonl').read_text(encoding='utf-8').splitlines() if line.strip()]
    return tuple([r for r in rows if ((r['run'],r['image']) in kept)==live] for live in (True,False))


def special(variant):
    """Every variant except an ordinary or enhanced rune is special. A variant name this tool does not know
    (a class that a user answer added to the model) is special too, so a new class only makes callers more careful."""
    return variant not in ORDINARY


def novel(variant): return variant not in VARIANTS  # a class the frozen benchmark never knew


def independent_detected(text):
    # A board file can echo the manual labels even with a DETECTED heading.
    markers=r'^\[TOS\] (?:SOLVE\b|FIRST_WAVE_CLEARED=|DRY_RUN=|BOARD — AFTER|PATH=|\w+_OVERRIDE=|SHIELD_IGNORED=)'
    if re.search(markers,text,re.M) or re.search(r'(?<!\S)--board(?:=|\s|$)',text):
        raise ValueError('A solver log is not an independent recognizer reading.')
    return detected(text)


def detected(text):
    lines = text.splitlines()
    headers = [i for i,line in enumerate(lines) if line == '[TOS] BOARD — DETECTED']
    raw = [i for i,line in enumerate(lines) if line.startswith('[TOS] BOARD_ROW')]
    if len(headers) == 1 and not raw:
        i = headers[0]+1
        while i < len(lines) and re.fullmatch(r'\[TOS\]\s+(?:\+[-+]+|\| c0 .*\|)', lines[i]):
            i += 1
        if i+5 >= len(lines) or not re.fullmatch(r'\[TOS\]\s+\+[-+]+',lines[i+5]):
            raise ValueError('Expected five DETECTED rows and a closing rule.')
        rows = []
        for n,line in enumerate(lines[i:i+5]):
            m = re.fullmatch(rf'\[TOS\] r{n}\s+\|(.+)\|',line)
            if not m: raise ValueError('Incomplete DETECTED table.')
            rows.append([s.strip() for s in m[1].split('|')])
    elif not headers and len(raw) == 5 and raw == list(range(raw[0],raw[0]+5)):
        rows = []
        for n,i in enumerate(raw):
            prefix = f'[TOS] BOARD_ROW{n}='
            if not lines[i].startswith(prefix): raise ValueError('Unordered raw board.')
            rows.append(lines[i][len(prefix):].split(','))
    else:
        raise ValueError('Expected exactly one DETECTED table or one raw BOARD_ROW block.')
    if len(rows) != 5 or any(len(r) != 6 for r in rows): raise ValueError('Expected 30 detected cells.')
    result = []
    for token in sum(rows,[]):
        if re.fullmatch(r'(Shock\?|Hurricane)\*?@?',token):
            result.append((token,None,'shocked' if token=='Shock?' else UNSCORED)); continue
        m = re.fullmatch(r'(Water|Fire|Wood|Light|Dark|Heart)(\^?~?#?%?\$?\+?&?!?\*?@?)',token)
        if not m: raise ValueError(f'Unknown recognizer label: {token!r}')
        # No suffix reports the base only. The classifier has no joint-overlay classes.
        variant={'':None,'^':'shocked','%':'no_dissolve'}.get(m[2],UNSCORED)
        result.append((token,m[1].lower(),variant))
    return result


def board_labels(path, key, data):
    tokens = board_tokens(path)
    label_hash = digest(path)
    exact = {(int(row['col']),int(row['row'])):row for row in records(data)
             if row['frame_sha256'] == key and row['label_sha256'] == label_hash and row['source'] == 'verified'}
    labels = []
    for k,t in enumerate(tokens):
        if ':' in t:
            b,v = explicit(t)
        elif (k%6,k//6) in exact:
            r = exact[k%6,k//6]; b,v = r['base'],r['variant']
        else:
            m = re.fullmatch(r'([wfgldh0-5])([*!x^~#]*)',t.lower())
            if not m: raise ValueError(f'Unsupported board token: {t!r}')
            base, flags = m.groups()
            # Blocked, frozen or hidden cells can contain a solver placeholder, not a visible base.
            b = None if set(flags) & set('x!#') else BASE['wfgldh'[int(base)] if base.isdigit() else base]
            v = {'':None,'x':'no_dissolve','x!':'no_dissolve','^':'shocked'}.get(flags,UNSCORED)
        labels.append((t,b,v))
    return labels


def observe(path, board=None, log=None, data=DATA):
    keep = not offline(data)
    im = frame(path, allow_half=True); key = digest(path)
    refs = {}
    if board: refs['verified'] = board_labels(board,key,data)
    if log: refs['recognizer'] = independent_detected(log.read_text(encoding='utf-8-sig'))
    path_model = rune_path(data)
    model_hash = digest(path_model)
    with np.load(path_model, allow_pickle=False) as model:
        if model['version'].item() != 1: raise ValueError('Unsupported shadow model.')
        x, bases, variants = model['x'], model['base'], model['variant']
        in_training = bool(np.any(model['frame_hash'] == key))
    scores = {name:dict(agree=0,compared=0,disagreements=[],unscored=[]) for name in refs}
    result = dict(timestamp=datetime.now(timezone.utc).isoformat(), run=path.resolve().parent.name, image=path.name,
                  sha256=key, model_sha256=model_hash, in_training=in_training,
                  board=str(board) if board else None, recognizer_log=str(log) if log else None, comparisons=scores, cells=[])
    for k,cell in enumerate(cells(im)):
        d = np.linalg.norm(x-features(cell),axis=1); i = int(d.argmin()); distance=float(d[i]); b,v=str(bases[i]),str(variants[i])
        entry = dict(col=k%6,row=k//6,base=b,variant=v,special=special(v),distance=round(distance,5),confidence=round(1/(1+distance),5))
        result['cells'].append(entry)
        for name, labels in refs.items():
            raw,rb,rv = labels[k]; s=scores[name]
            unscored=rv==UNSCORED or (rb is None and rv is None)
            if not unscored:
                s['compared'] += 1
                # A reference without a suffix means a plain rune. A new class is never plain: report it, do not agree.
                if rb in (None,b) and (rv==v or (rv is None and not novel(v))): s['agree'] += 1; continue
            dest=data/'disagreements'/key/f'{k%6}-{k//6}.png'
            if keep:
                dest.parent.mkdir(parents=True,exist_ok=True)
                if not cv2.imwrite(str(dest),cell): raise OSError(dest)
            s['unscored' if unscored else 'disagreements'].append(dict(**entry, reference=raw,reference_base=rb,reference_variant=rv,
                                           references={source:values[k][0] for source,values in refs.items()},
                                           crop=dest.relative_to(data).as_posix()))
    if keep:
        with (data/'shadow.jsonl').open('a',encoding='utf-8') as f: f.write(json.dumps(result,ensure_ascii=False)+'\n')
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('png',type=Path,nargs='?')
    p.add_argument('--board',type=Path); p.add_argument('--recognizer-log',type=Path)
    p.add_argument('--count',action='store_true',help='No picture: count the rows of shadow.jsonl (read only)'); a=p.parse_args()
    if (a.png is None)!=a.count: p.error('Give one picture, or --count alone.')
    if a.count:
        live,other=count()
        print(f'{len(live)+len(other)} rows: {len(live)} with their picture in the recordings, {len(other)} without it (a replay or a test: do not count them)'); return
    obs=observe(a.png,a.board,a.recognizer_log)
    for r in range(5): print(' | '.join(f"{c['base']}:{c['variant']} {c['confidence']:.3f}" for c in obs['cells'][r*6:r*6+6]))
    extra=[f"({c['col']},{c['row']}) {c['base']}:{c['variant']}" for c in obs['cells'] if novel(c['variant'])]
    if extra: print('Special, learned from user answers (treat as unknown, never as ordinary):',', '.join(extra))
    for name,s in obs['comparisons'].items(): print(f"{name}: {s['agree']}/{s['compared']} comparable cells agree; {len(s['unscored'])} unscored")
    print('Shadow only. Confidence = 1/(1+distance), not a probability. Training frame:',obs['in_training'])
    if offline(DATA): print('A test or a replay: no row in shadow.jsonl.')


if __name__=='__main__': main()
