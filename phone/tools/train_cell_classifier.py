"""Offline 1-nearest-neighbor baseline. Hold out each verified run in turn. No live inference."""
from collections import Counter
import csv
from hashlib import sha256
from pathlib import Path

import cv2
import numpy as np

DATA = Path(__file__).resolve().parents[1] / 'datasets/cells'
BASES = ('water', 'fire', 'wood', 'light', 'dark', 'heart', 'unknown')
VARIANTS = ('normal', 'enhanced', 'shocked', 'no_dissolve', 'fog_unknown')


def features(cell):
    patch = cv2.resize(cell, (32, 32), interpolation=cv2.INTER_AREA)
    hsv = cv2.cvtColor(patch, cv2.COLOR_BGR2HSV)
    hist = cv2.calcHist([hsv], [0, 1, 2], None, [18, 4, 4], [0, 180, 0, 256, 0, 256]).ravel()
    gray = cv2.cvtColor(patch, cv2.COLOR_BGR2GRAY).astype(np.float32)
    dx, dy = cv2.Sobel(gray, -1, 1, 0), cv2.Sobel(gray, -1, 0, 1)
    magnitude, angle = cv2.cartToPolar(dx, dy, angleInDegrees=True)
    # Nine unsigned gradient bins in each 8x8 region of the 32x32 patch.
    bins = (angle % 180 // 20).astype(int)
    shape = np.concatenate([np.bincount(bins[y:y+8, x:x+8].ravel(), magnitude[y:y+8, x:x+8].ravel(), minlength=9)
                            for y in range(0, 32, 8) for x in range(0, 32, 8)])
    return np.concatenate((np.sqrt(hist / hist.sum()), shape / max(np.linalg.norm(shape), 1e-8)))


def matrix(title, names, truth, guesses):
    print(f'{title}: actual rows / predicted columns', *names)
    counts = Counter(zip(truth, guesses))
    for a in names:
        print(a, *(counts[a, b] for b in names))


def main():
    with (DATA / 'manifest.csv').open(encoding='utf-8', newline='') as file:
        rows = list(csv.DictReader(file))
    vectors, hashes = [], []
    for row in rows:
        cell = cv2.imread(str(DATA / row['crop']))
        if cell is None or cell.shape != (180, 180, 3):
            raise ValueError(f"Invalid crop: {row['crop']}")
        vectors.append(features(cell))
        hashes.append(sha256(cell.tobytes()).digest())
    x = np.asarray(vectors)
    actual, predicted = [], []
    groups = sorted({r['run'] for r in rows if r['source'] == 'verified'})
    if len(groups) < 2:
        raise ValueError('At least two verified run folders are necessary.')
    for group in groups:
        test = [i for i, r in enumerate(rows) if r['run'] == group and r['source'] == 'verified']
        held_hashes = {hashes[i] for i in test}
        train = [i for i, r in enumerate(rows) if r['run'] != group and hashes[i] not in held_hashes]
        if not train:
            raise ValueError('No independent training samples.')
        # Fit 1-NN by retaining only this fold's training vectors and labels.
        training = x[train]
        hits = 0
        for i in test:
            neighbor = train[np.argmin(np.sum((training - x[i])**2, axis=1))]
            a = (rows[i]['base'], rows[i]['variant'])
            p = (rows[neighbor]['base'], rows[neighbor]['variant'])
            actual.append(a)
            predicted.append(p)
            hits += (a == p)
        print(f'Holdout {group}: train={len(train)} joint={hits}/{len(test)}')
    bases, variants = zip(*actual)
    pred_base, pred_var = zip(*predicted)
    matrix('Base', BASES, bases, pred_base)
    matrix('Variant', VARIANTS, variants, pred_var)
    print('Variant: correct variant / support; correct base AND variant / support')
    for v in VARIANTS:
        indices = [i for i, a in enumerate(variants) if a == v]
        n = len(indices)
        nr = len({r['run'] for r in rows if r['variant'] == v and r['source'] == 'verified'})
        if not n:
            print(v, 'no verified examples')
            continue
        hits = sum(variants[i] == pred_var[i] for i in indices)
        joint = sum(actual[i] == predicted[i] for i in indices)
        print(f'{v}: {hits}/{n} ({hits/n:.1%}); {joint}/{n} ({joint/n:.1%}); {nr} runs' +
              ('; sparse support' if n < 20 or nr < 3 else ''))
    known = [i for i, b in enumerate(bases) if b != 'unknown']
    print(f'Known base: {sum(bases[i] == pred_base[i] for i in known)}/{len(known)}')
    hits = sum(a == p for a, p in zip(actual, predicted))
    print(f'Overall joint: {hits}/{len(actual)} ({hits/len(actual):.1%}). Verified test cells only.')


if __name__ == '__main__':
    main()
