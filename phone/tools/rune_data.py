"""Offline rune frames and explicit manual labels. Coordinates are zero-based."""
import csv
from hashlib import sha256
from pathlib import Path
import tempfile

import cv2
import layout   # board origin and cell size of the game version in layouts/CURRENT
BASES = ('water', 'fire', 'wood', 'light', 'dark', 'heart', 'unknown')
VARIANTS = ('normal', 'enhanced', 'shocked', 'no_dissolve', 'fog_unknown')   # the frozen benchmark list: new states (monochrome, race_mark ...) are NOT added here


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def frame(path, allow_half=False):
    with path.open('rb') as f:
        if f.read(8) != b'\x89PNG\r\n\x1a\n': raise ValueError('Use a PNG capture.')
    im = cv2.imread(str(path))
    if im is not None and im.shape == (1170,540,3) and allow_half:
        # Work order 134: the reference pixels on every machine (cv2.resize differs between the x86-64 and the arm64 build). Imported here,
        # not at the top: the portable set of the freeze probe (rune_data.py, layout.py, train_cell_classifier.py) reads full-size frames only.
        import native_frame
        return native_frame.up2(im)
    if im is None or im.shape != (2340,1080,3):
        raise ValueError('Expected a full portrait board capture.')
    return im


def cells(im):
    b = layout.load().board()
    top, left, cell = b['top'], b['left'], b['cell']
    for r in range(5):
        for c in range(6):
            yield im[top+cell*r:top+cell*(r+1), left+cell*c:left+cell*(c+1)]


def explicit(token):
    b, sep, v = token.partition(':')
    if sep != ':' or b not in BASES or v not in VARIANTS or (v == 'fog_unknown' and b != 'unknown'):
        raise ValueError(f'Expected base:variant, got {token!r}.')
    return b, v


# Classes a user answer can add to the 1-NN model. The class name is the saved answer label itself:
# base + ':' + the states in checkbox order joined by ';' (fogged is written fog_unknown), for example
# 'wood:locked' or 'wood:locked;disaster_mark'. A multi-state answer is ONE class of its own, never split
# into its states, so a combined overlay cannot be mistaken for either single state. The benchmark knows only VARIANTS.
def extended(token):
    """(base, variant) of a trainable class label, also a state the benchmark does not know. Raises ValueError."""
    b, sep, v = token.partition(':')
    names = v.split(';')
    if (sep != ':' or b not in BASES or any(not n or ':' in n or len(n) > 80 or not n.isprintable() or n.strip() != n for n in names)
            or len(set(names)) != len(names)):
        raise ValueError(f'Not a trainable class label: {token!r}.')
    return b, v


def is_benchmark_class(token):
    try: explicit(token)
    except ValueError: return False
    return True


def records(data):
    out = []
    for p in [data/'manifest.csv', data/'manual.csv']:
        if p.name == 'manual.csv' and not p.exists():
            continue
        with p.open(encoding='utf-8', newline='') as f:
            out.extend(csv.DictReader(f))
    return out


def append_board(data, png, board):
    from build_cell_dataset import board_tokens
    labels = [explicit(t) for t in board_tokens(board)]
    im = frame(png)
    key, label_hash = digest(png), digest(board)
    all_rows = records(data)
    if any(row['frame_sha256'] == key for row in all_rows):
        raise ValueError('This capture is already in the dataset.')
    dest = data/'manual'/key
    dest.parent.mkdir(parents=True, exist_ok=True)
    manifest = data/'manual.csv'
    old = [r for r in all_rows if r['crop'].startswith('manual/')]
    with tempfile.TemporaryDirectory(dir=data) as tmp:
        stage=Path(tmp)/'board'; stage.mkdir(); rows=[]
        for k, ((base, variant), crop) in enumerate(zip(labels, cells(im))):
            c, r = k%6, k//6
            filename=f'{c}-{r}.png'
            if not cv2.imwrite(str(stage/filename), crop): raise OSError(filename)
            rows.append(dict(run=png.resolve().parent.name, frame=png.name, board=board.name, source='verified', col=c, row=r,
                             token=f'{base}:{variant}', base=base, variant=variant, crop=(dest/filename).relative_to(data).as_posix(),
                             frame_sha256=key, label_sha256=label_hash))
        fresh=Path(tmp)/'manifest.csv'
        with fresh.open('w', encoding='utf-8', newline='') as f:
            writer=csv.DictWriter(f,fieldnames=rows[0]); writer.writeheader(); writer.writerows(old+rows)
        stage.rename(dest)
        fresh.replace(manifest)
