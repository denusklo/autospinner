"""Build a historical example from saved files. Never import the archive's device scripts."""
import argparse
from pathlib import Path
import shutil

from inventory import export, record, screen
from portrait_archive import archive_pairs

# These historical popups have no number. Keep all seven slots for review.
SLOTS = ('320', '412', '162', '156', '204', '335', '1')


def build(parent, output):
    source, pairs = next(archive_pairs())
    run = parent / ('example-' + source)
    run.mkdir(parents=True, exist_ok=True)
    reader = screen.engine()
    for slot in SLOTS:
        pair = next(p for p in pairs if p['slot'] == slot)
        args = []
        for k in ('grid', 'detail'):
            src = pair[k]
            rel = src.relative_to(next(p for p in src.parents if p.name == source))
            out = run / rel; out.parent.mkdir(parents=True, exist_ok=True)
            if out.exists() and out.read_bytes() != src.read_bytes():
                raise ValueError(f'Archive sample changed: {out}')
            if not out.exists():
                shutil.copyfile(src, out)
            args.append(rel)
        row = record(run, slot, *args, pair['col'], pair['row'], pair['center_y'], 'popup', reader)
        print(slot, row['status'], row.get('name') or row.get('reason'), flush=True)
    export(run, output)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__); p.add_argument('parent', type=Path); p.add_argument('output', type=Path)
    a = p.parse_args(); build(a.parent.resolve(), a.output)
