"""One-off clean-up (work order 50): 'normal' means no state, so a saved answer that ticks 'normal' together with
another state (heart:normal;go) becomes the answer without 'normal' (heart:go).

  normalise_states.py [--review DIR] [--labelled DIR]            dry run: list the rows that would change
  normalise_states.py [--review DIR] [--labelled DIR] --apply    rewrite review/labels.csv and labelled/labels.csv

The review sheet is written with today's columns (a sheet from before work order 50 gains the empty column 'extra'). Only the 'state' and 'label' fields change (the label is built again by review_queue.rune_label). Evidence, time, remarks
and pixels stay. Run it again at any time: a second run changes nothing. After --apply, refit so the classifier
class heart:normal;go becomes heart:go: python phone/tools/learn.py all. No device access."""
import argparse
import csv
import os
from pathlib import Path
import sys
import tempfile

import labelled
import review_queue as q


def fixed_state(state):
    """The state text without 'normal' when another state is present, else the same text."""
    names = q.state_names(state)
    kept = q.drop_normal(names)
    return ';'.join(kept) if kept != names else state


def review_rows(review, apply):
    changes = []
    def update(rows):
        for key, row in rows.items():
            state = row.get('state') or ''
            if not state or not row.get('base'):
                continue
            new = fixed_state(state)
            if new != state:
                changes.append((key, row.get('label', ''), q.rune_label(row['base'], new)))
                if apply:
                    row['state'], row['label'] = new, q.rune_label(row['base'], new)
    if not (review / 'labels.csv').exists():
        return changes
    if apply:
        q.change(review, update)
    else:
        update(q.sheet(review))
    return changes


def labelled_rows(root, apply):
    changes = []
    if not (root / 'labels.csv').exists():
        return changes
    rows = labelled.catalogue(root, include_withdrawn=True)
    for sample, row in rows.items():
        if row['type'] == 'portrait' or not row['state']:
            continue
        new = fixed_state(row['state'])
        if new != row['state']:
            changes.append((sample, row['type'] + ':' + row['state'], row['type'] + ':' + new))
            if apply:
                row['state'] = new
    if apply and changes:
        lock = root / 'writing.lock'
        with lock.open('x'):
            pass
        try:
            with tempfile.NamedTemporaryFile('w', dir=root, encoding='utf-8', newline='', delete=False) as out:
                w = csv.DictWriter(out, fieldnames=labelled.FIELDS, lineterminator='\n')
                w.writeheader()
                w.writerows(rows[k] for k in sorted(rows))
            os.replace(out.name, root / 'labels.csv')
        finally:
            lock.unlink()
    return changes


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--review', type=Path, default=q.REVIEW)
    p.add_argument('--labelled', type=Path, default=q.REVIEW.parent / 'labelled')
    p.add_argument('--apply', action='store_true')
    a = p.parse_args(argv)
    total = 0
    for name, found in (('review sheet', review_rows(a.review, a.apply)), ('labelled sheet', labelled_rows(a.labelled, a.apply))):
        for key, old, new in found:
            print(f'{name}: {key[:12]}  {old}  ->  {new}')
        total += len(found)
    print(f'{total} row(s) {"changed" if a.apply else "would change (dry run; add --apply)"}.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
