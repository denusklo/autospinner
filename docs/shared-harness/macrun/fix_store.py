"""Status: COMPLETE
Purpose: on the second machine, in the caller's OWN copy of the saved answers (TOS_REVIEW, made by macrun.sh prep or by run-tests.js; issues #147 and #176): the pictures that the answers cite have the names of the PC.
The same files stand below TOS_SHOTS, so the names are written again. An item has the hash of its JSON as its name: it gets its new name here and in the sheets. The tracked catalogue
phone/datasets/labelled goes beside the copy, as on the PC, and a link to the cell models (TOS_CELLS_DATA). Nothing else changes, and no other store is ever touched.
NOT done: phone/tools/learn-hold.json is a tracked file with names of the PC, so an answer on hold would count in the copy. No answer is on hold (2026-12-28).
Usage (macrun.sh prep and run-tests.js do it, in the working copy): python -B .scratch/fix_store.py
Tests: test_macrun.py."""
import csv
import hashlib
import json
import os
import re
import shutil
import sys
from pathlib import Path

WINDOWS = 'C:\\Projects\\autospinner\\phone\\screenshots\\'


def moved(name, shots):
    """The name of a recording on this machine; every other value as it is."""
    if isinstance(name, str) and name.replace('/', '\\').lower().startswith(WINDOWS.lower()):
        return shots + '/' + name.replace('/', '\\')[len(WINDOWS):].replace('\\', '/')
    return name


def fix_items(review, shots):
    """{old name of an item: new name}. An item whose name is not the hash of its JSON is left alone."""
    names = {}
    for folder in sorted((review / 'items').iterdir()):
        path = folder / 'item.json'
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != folder.name:
            continue
        meta = json.loads(path.read_bytes())
        files = {key: moved(value, shots) for key, value in meta.get('files', {}).items()}
        if files == meta.get('files', {}):
            continue
        meta['files'] = files
        raw = json.dumps(meta, sort_keys=True, ensure_ascii=False).encode('utf-8')
        names[folder.name] = hashlib.sha256(raw).hexdigest()
        path.write_bytes(raw)
        folder.rename(folder.with_name(names[folder.name]))
    return names


def fix_sheet(path, names, shots):
    """The sheet of the answers: the names of the pictures and of the items. Returns the number of answers about a renamed item."""
    with path.open(encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f)
        rows, fields = list(reader), reader.fieldnames
    for row in rows:
        row['evidence'], row['id'] = moved(row['evidence'], shots), names.get(row['id'], row['id'])
    with path.open('w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fields, lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    return sum(row['id'] in names.values() for row in rows)


def with_new_names(text, names):
    return re.sub(r'\b[0-9a-f]{64}\b', lambda found: names.get(found[0], found[0]), text)


def fix_questions(review, names, queue):
    """A question sheet has the hash of its items as its name (`queue`: phone/tools/review_queue.py). Returns the number of the sheets."""
    asked = 0
    for path in sorted((review / 'questions').glob('question-*.md')):
        text = with_new_names(path.read_text(encoding='utf-8-sig'), names)
        keys = [found[1] for found in queue.QuestionIndex.marker.finditer(queue.normalize_lines(text))]
        if keys:
            path.unlink()
            path.with_name('question-' + queue.prompt_version(' '.join(keys))[:24] + '.md').write_text(text, encoding='utf-8')
            asked += 1
    return asked


def main():
    review, shots = Path(os.environ['TOS_REVIEW']), os.environ['TOS_SHOTS']
    if not (review.name == 'review' and review.parent.name.endswith('.data')):
        sys.exit(f'fix_store.py: {review} is not the copy of macrun.sh prep or of run-tests.js')
    names = fix_items(review, shots)
    answers = fix_sheet(review / 'labels.csv', names, shots)
    for path in [*review.glob('*.jsonl'), *review.glob('labels-quarantine.csv')]:
        path.write_text(with_new_names(path.read_text(encoding='utf-8'), names), encoding='utf-8')
    sys.path.insert(0, 'phone/tools')
    import review_queue
    asked = fix_questions(review, names, review_queue)
    beside = review.parent / 'labelled'
    shutil.rmtree(beside, ignore_errors=True)
    shutil.copytree('phone/datasets/labelled', beside)
    cells = review.parent / 'cells'
    if os.name == 'posix' and os.environ.get('TOS_CELLS_DATA') and not cells.is_symlink():   # (Windows runs only the tests of this program, and a link needs a right there)
        cells.symlink_to(os.environ['TOS_CELLS_DATA'], target_is_directory=True)
    print(f'saved answers: {len(names)} items and {asked} question sheets with the names of this machine, {answers} answers about them')


if __name__ == '__main__':
    main()
