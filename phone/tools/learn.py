"""Learn from user answers: import the crop, fit a candidate model, promote only without regression.

After every user answer (review page or the pi ask_user tool) this runs, in this order:
  1. labelled.persist: the answered crop becomes a portable, tracked row in phone/datasets/labelled
     (only the selected interior pixels; the full screen and private remarks stay local).
  2. retrain.fit for the kind (cells or portraits): a CANDIDATE model with the new row. It is promoted
     only when no benchmark class regresses on the frozen held-out set (retrain's own comparison; the
     previous version stays on disk, `retrain.py rollback` restores it).
  3. known_states reads the review sheet directly, so it sees the answer at once (no step needed).
Conflicts: answers for IDENTICAL pixels that name different runes/cards are never imported or trained on;
they are reported (the earlier import, if any, stays until the user answers again). Answers to the SAME
sample are not conflicts: the latest wins.

New classes: a USER answer for a state the frozen benchmark lacks (wood:locked, heart:go, a custom name) trains the
1-NN model. The class is the saved label: base:states in checkbox order joined by ';' (a multi-state answer such as
wood:locked;disaster_mark is ONE class, never split). Non-user sources cannot create a class. Known classes keep the
no-regression rule on the frozen benchmark; a new class with 4 or more distinct samples keeps n//4 of them in
models/extra-holdout.* and later fits must not regress on it. Consumers treat any variant other than normal/enhanced as special.
Each answer is reported as trained (class, exemplars before -> after), held, refused or not trainable, with the reason.

Which reader learns: the Python 1-NN classifiers (phone/tools model store: shadow_board, freeze_live,
freeze_probe, the checks). The rule-based reader in phone/autospin.js does NOT learn from answers.

  learn.py answer ITEM_ID [--wait SEC]   import one answer, fit its kind (background after --wait seconds)
  learn.py all                            import and fit every answer in the review queue (backlog)
  learn.py status                         last result of a background fit
No device access; never sends phone input.
"""
import argparse
import contextlib
from datetime import datetime, timezone
import io
import json
from pathlib import Path
import subprocess
import sys
import time

import labelled
import retrain
import review_queue as q
from model_store import DATASETS, active, check

HERE = Path(__file__).resolve()
HOLD_FILE = HERE.with_name('learn-hold.json')   # answers held out of learning until corrected
KINDS = retrain.KINDS


def paths(datasets=DATASETS):
    datasets = Path(datasets)
    return datasets / 'review', datasets / 'labelled'


def user_answers(review):
    """(key, row, meta) of every recognition answer given by the user (decisions are not training data)."""
    questions = q.QuestionIndex(review)
    for key, row in q.sheet(review).items():
        if row.get('who') != 'user' or row.get('answer') or row.get('source') != 'user' or not row.get('label'):
            continue
        meta = q.item(review, key)
        if questions.recognition(key, meta):
            yield key, row, meta


def load_hold(path=None):
    path = Path(path or HOLD_FILE)
    return json.loads(path.read_text(encoding='utf-8')).get('items', {}) if path.is_file() else {}


def state_hold_reason(line):
    """Work order 86: why this saved user answer is held by the rule of its state names and handling (review_queue.state_hold), or None. A held answer stays in the
    review sheet (the user's words are kept); it is not trained, not a state example and no rule of the gate; it is still imported into the portable catalogue like every answer (nothing is deleted)."""
    if line.get('who') != 'user' or line.get('answer') or not line.get('state'):
        return None
    return q.state_hold(line.get('state'), line.get('handling'))


def is_held(line, hold=None):
    """True while this saved answer (id and time) is on hold in learn-hold.json (the commander's hold: not imported, not trained). The hold of the rule of the state
    names (state_hold_reason) is NOT this: such an answer is stored and imported as before and only skipped by training, examples and the gate."""
    entry = (load_hold() if hold is None else hold).get(line.get('id'))
    return bool(entry and line.get('who') == 'user' and line.get('time') == entry.get('answer_time'))


def held_items(review, hold=None):
    """{review id: reason} of answers that are on hold NOW: the saved answer still has the time recorded in the
    hold file. A newer answer (the user's correction) lifts the hold by itself."""
    rows = q.sheet(review)
    out = {}
    for key, entry in (load_hold() if hold is None else hold).items():
        row = rows.get(key)
        if row and row.get('who') == 'user' and row.get('time') == entry.get('answer_time'):
            out[key] = entry.get('reason', 'held')
    return out


def state_holds(review):
    """{review id: reason} of the user answers that the rule of the state names holds NOW (work order 86). Computed from the saved answers, so it needs no file;
    nothing is withdrawn from the portable catalogue for these (existing rows stay)."""
    out = {}
    for key, row in q.sheet(review).items():
        reason = state_hold_reason(row)
        if reason:
            out[key] = reason
    return out


def hold_report(review):
    """One line per held answer (the commander's list): the hold file and the state-name rule, each with its reason."""
    rows = q.sheet(review)
    lines = []
    for key, why in sorted({**state_holds(review), **held_items(review)}.items()):
        label = (rows.get(key) or {}).get('label', '?')
        lines.append(f'HELD {key[:12]} {label!r}: {why}')
    return lines


def withdraw_rows(root, samples):
    """Remove portable rows (and crops no other row uses) of held samples: a held answer must not stay in the training data."""
    root = q.guard_data(root)
    path = root / 'labels.csv'
    if not samples or not path.is_file():
        return 0
    lock = root / 'writing.lock'
    with lock.open('x'):
        pass
    try:
        rows = labelled.catalogue(root, include_withdrawn=True)
        gone = [r for k, r in rows.items() if k in samples]
        if not gone:
            return 0
        keep = {k: r for k, r in rows.items() if k not in samples}
        import csv
        with path.open('w', encoding='utf-8', newline='') as out:
            w = csv.DictWriter(out, fieldnames=labelled.FIELDS, lineterminator='\n')
            w.writeheader()
            w.writerows(keep[k] for k in sorted(keep))
        used = {r['crop'] for r in keep.values()}
        for r in gone:
            if r['crop'] not in used:
                (root / r['crop']).unlink(missing_ok=True)
        return len(gone)
    finally:
        lock.unlink()


def identity(row):
    base, state = row.get('base') or '', row.get('state') or ''
    return (row['label'].split(':')[0] if row['label'] else base, frozenset(q.state_names(state)) if state else frozenset(),
            row.get('handling', ''))


def find_conflicts(review):
    """Answers that name different things for identical pixels. After collapsing each sample to its latest
    answer, two samples with the same pixels and a different answer conflict. Returns (excluded ids, pixel hashes, report)."""
    latest = {}
    for key, row, meta in user_answers(review):
        sample = labelled.sample_key(meta)
        if sample not in latest or row['time'] > latest[sample][1]['time']:
            latest[sample] = (key, row, meta)
    by_pixels = {}
    for key, row, meta in latest.values():
        by_pixels.setdefault(meta.get('crop_hash'), []).append((key, row))
    ids, pixels, report = set(), set(), []
    for crop_hash, entries in by_pixels.items():
        kinds = {(identity(r)[0], identity(r)[1]) if q.item(review, k)['kind'] == 'cells' else r['label'] for k, r in entries}
        if crop_hash and len(kinds) > 1:
            pixels.add(crop_hash)
            ids.update(k for k, _ in entries)
            report.append(dict(pixels=crop_hash[:12], items=[k[:12] for k, _ in entries],
                               answers=sorted(str(r['label']) for _, r in entries)))
    return ids, pixels, report


def overall(data):
    folder = active(data)
    if not folder:
        return None, None
    scores = json.loads((folder / 'scores.json').read_bytes())
    return folder.name, scores['metrics']['overall']


def set_exclusions(review):
    """Tell retrain which answers never train: conflicts and held answers (also in the background fit process)."""
    ids, pixels, report = find_conflicts(review)
    held = held_items(review)
    by_state = state_holds(review)   # work order 86: never trained (the answer stays stored; nothing is withdrawn)
    retrain.EXCLUDE.clear(); retrain.EXCLUDE.update(ids | set(held) | set(by_state))
    retrain.HOLD_REASON.clear(); retrain.HOLD_REASON.update(by_state)
    retrain.EXCLUDE_PIXELS.clear(); retrain.EXCLUDE_PIXELS.update(pixels)
    return ids, report, held


def held_marks(review):
    """(review ids, sample keys) of the answers on hold now."""
    held = held_items(review)
    samples = set()
    for key in held:
        with contextlib.suppress(Exception):
            samples.add(labelled.sample_key(q.item(review, key)))
    return set(held), samples


def rows_of(folder):
    return json.loads((Path(folder) / 'rows.json').read_bytes())


def is_tainted(rows, ids, samples):
    """True when a model row was trained from an answer that is on hold now."""
    return any(r.get('review_id') in ids or (r.get('sample') and r['sample'] in samples) for r in rows)


def heal_held(kind, review, datasets=DATASETS):
    """A hold added AFTER the answer was trained: the active model still holds its row. Restore the newest model
    version that has no row of a held answer (retrain's rollback); the fit that follows retrains from there with
    every other answer. Returns {'from': 'vN', 'to': 'vM'} or None when the active model is clean. Needs the model lock."""
    ids, samples = held_marks(review)
    data = Path(datasets) / kind
    folder = active(data)
    if not (ids or samples) or not folder or not is_tainted(rows_of(folder), ids, samples):
        return None
    root = data / 'models'
    retrain.snapshot(root, kind)
    for n in range(int(folder.name[1:]) - 1, 0, -1):
        old = root / f'v{n}'
        if not old.is_dir():
            continue
        check(old)
        if not is_tainted(rows_of(old), ids, samples):
            retrain.set_active(root, old.name)
            return {'from': folder.name, 'to': old.name}
    raise ValueError(f'{kind}: every model version holds a held answer; no clean version to restore')


def fit_kind(kind, review, datasets=DATASETS):
    """retrain.fit for one kind under its lock; returns a result dict (never raises for a refused fit)."""
    set_exclusions(review)
    retrain.OUTCOMES.clear()
    data = Path(datasets) / kind
    started = time.monotonic()
    log = io.StringIO()
    result = dict(kind=kind, before=None, after=None, promoted=None, error=None, rolled_back=None)
    try:
        with retrain.locked(data), contextlib.redirect_stdout(log):
            result['before'] = overall(data)
            result['rolled_back'] = heal_held(kind, review, datasets)   # a hold added after training: restore, then refit
            promoted = retrain.fit(kind, data, review)
        result['promoted'] = bool(promoted)
    except FileExistsError:
        result['error'] = 'another fit is running; this answer is imported and joins the next fit'
    except (ValueError, OSError, KeyError) as e:
        result['error'] = str(e)
    result['after'] = overall(data)
    if result['before'] is None:
        result['before'] = result['after']
    result['answers'] = answer_outcomes(kind, review)
    result['log'] = log.getvalue().strip()
    result['seconds'] = round(time.monotonic() - started, 2)
    return result


def answer_outcomes(kind, review):
    """What the last fit did with each user answer of this kind: trained, held, refused or not trainable (with the reason)."""
    out = []
    for key, row, meta in user_answers(review):
        if meta['kind'] != kind:
            continue
        o = retrain.OUTCOMES.get(labelled.sample_key(meta))
        if o is None:
            if key in retrain.HOLD_REASON:
                o = dict(status='held', reason=retrain.HOLD_REASON[key] + ' (stored, never trained)')
            elif key in retrain.EXCLUDE:
                o = dict(status='held', reason='on hold or in conflict, so it is not trained on')
            elif key in retrain.REFUSED:
                o = dict(status='refused', reason=retrain.REFUSED[key])
            else:
                o = dict(status='not trainable', reason='the fit found no training row for it (not imported, or an older answer for the same sample replaced it)')
        out.append(dict(id=key, label=row['label'], **{k: v for k, v in o.items() if k != 'label'}))
    return out


def import_answers(review, labelled_root, keys=None):
    """Import answers into the portable catalogue; returns {'imported': [...], 'unchanged': n, 'refused': {id: why}}."""
    ids, report, held = set_exclusions(review)
    held_samples = {labelled.sample_key(q.item(review, k)) for k in held}
    withdrawn = withdraw_rows(labelled_root, held_samples)
    by_state = state_holds(review)   # work order 86: listed with the others; imported as before (stored), never withdrawn, skipped by training, examples and the gate
    out = dict(imported=[], unchanged=0, refused={}, conflicts=report, kinds=set(), held={**by_state, **held}, withdrawn=withdrawn)
    sheet = q.sheet(review)
    known = labelled.catalogue(labelled_root, include_withdrawn=True)
    for key, row, meta in user_answers(review):
        if keys is not None and key not in keys:
            continue
        out['kinds'].add(meta['kind'])
        if key in held:
            continue                       # on hold until the user corrects it (listed in the result)
        if key in ids:
            out['refused'][key] = 'conflicting answers for identical pixels'
            continue
        done = known.get(labelled.sample_key(meta))
        if done and done['time'] == row['time']:   # this exact answer is already in the catalogue
            out['unchanged'] += 1
            continue
        try:
            if labelled.persist(review, sheet[key], labelled_root):
                out['imported'].append(key)
            else:
                out['unchanged'] += 1
        except ValueError as e:
            out['refused'][key] = str(e)
    return out


def learn(review=None, key=None, *, datasets=DATASETS, fit=True, wait=5.0, background=False):
    """Import the answer of `key` (all answers when None) and fit candidate models for its kind(s).
    wait: seconds to wait for the fit; when it takes longer it keeps running in a background process and the
    result says so (see `learn.py status`). background=False runs the fit in this process (tests)."""
    q.guard_data(datasets)   # an eval or test run never writes the real labelled data or models (even with an own review folder)
    review_dir, labelled_root = paths(datasets) if review is None else (Path(review), Path(datasets) / 'labelled')
    started = time.monotonic()
    result = import_answers(review_dir, labelled_root, None if key is None else {key})
    kinds = sorted(result.pop('kinds'))
    result.update(fits=[], seconds=0.0, background=False)
    if fit and kinds:
        if not background:
            result['fits'] = [fit_kind(k, review_dir, datasets) for k in kinds]
        else:
            result['fits'], result['background'] = run_fits_with_budget(kinds, review_dir, datasets, wait)
    if key is not None:   # `answer ITEM`: report this answer only
        for f in result['fits']:
            f['answers'] = [a for a in f.get('answers', []) if a['id'] == key]
    result['seconds'] = round(time.monotonic() - started, 2)
    return result


def status_path(review):
    return Path(review) / 'learn-status.json'


def run_fits_with_budget(kinds, review, datasets, wait):
    """Start one detached process per kind and wait up to `wait` seconds for the results."""
    procs = []
    for kind in kinds:
        out = status_path(review).with_name(f'learn-{kind}.json')
        out.unlink(missing_ok=True)
        cmd = [sys.executable, '-B', str(HERE), '_fit', kind, '--review', str(review), '--datasets', str(datasets), '--out', str(out)]
        procs.append((kind, out, subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)))
    deadline = time.monotonic() + wait
    fits, running = [], False
    for kind, out, proc in procs:
        try:
            proc.wait(timeout=max(0.0, deadline - time.monotonic()))
            fits.append(json.loads(out.read_text(encoding='utf-8')) if out.exists() else dict(kind=kind, error='fit produced no result'))
        except subprocess.TimeoutExpired:
            running = True
            fits.append(dict(kind=kind, promoted=None, running=True,
                             note=f'still fitting after {wait:g} s; it keeps running and writes {out.name} when done'))
    return fits, running


def summary(result):
    """One short text for a human or an agent."""
    lines = [f"imported {len(result['imported'])} answer(s), {result['unchanged']} already known, {len(result['refused'])} refused, {len(result.get('held', {}))} held"]
    for key, why in result.get('held', {}).items():
        lines.append(f'HELD {key[:12]} (not trained on): {why}')
    if result.get('withdrawn'):
        lines.append(f"removed {result['withdrawn']} held row(s) from the portable catalogue")
    for c in result['conflicts']:
        lines.append(f"CONFLICT identical pixels {c['pixels']}: {', '.join(c['answers'])} (not trained on)")
    for key, why in result['refused'].items():
        lines.append(f'refused {key[:12]}: {why}')
    for f in result['fits']:
        if f.get('running'):
            lines.append(f"{f['kind']}: {f['note']}")
        elif f.get('error'):
            lines.append(f"{f['kind']}: no new model ({f['error']})")
        else:
            (vb, sb), (va, sa) = f['before'] or (None, None), f['after'] or (None, None)
            log = f.get('log') or ''
            if f.get('rolled_back'):
                lines.append(f"{f['kind']}: a held answer was in model {f['rolled_back']['from']}; restored {f['rolled_back']['to']} and refitted without it")
            answers = f.get('answers') or []
            if f['promoted']:
                verdict = 'promoted'
            elif 'regressions' in log and 'Published' not in log:
                verdict = 'candidate NOT promoted (it regresses on a protected holdout; kept)'
            elif answers:
                verdict = 'model unchanged (see each answer)'
            else:
                verdict = 'no answer of this kind to learn from, no change'
            lines.append(f"{f['kind']}: {verdict}; model {vb} {sb} -> {va} {sa} on the frozen benchmark ({f['seconds']} s)")
            done = [a for a in answers if a['status'] == 'already trained']
            if len(done) > 3:   # a backlog run: one line for the answers that need no action
                lines.append(f'  {len(done)} answers already trained: their pixels are already exemplars of their class')
                answers = [a for a in answers if a['status'] != 'already trained']
            for a in answers:
                lines.append('  ' + answer_line(a))
    return '\n'.join(lines)


def answer_line(a):
    """One exact sentence per answer."""
    head = f"answer {a['id'][:12]} '{a['label']}': {a['status']}"
    if a['status'] == 'trained' or 'exemplars_before' in a:
        head += f" (class {a['label']}, exemplars {a.get('exemplars_before')} -> {a.get('exemplars_after')})"
    return head + (f": {a['reason']}" if a.get('reason') else '')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('action', choices=('answer', 'all', 'status', '_fit'))
    parser.add_argument('target', nargs='?', help='item ID (answer) or kind (_fit)')
    parser.add_argument('--review', type=Path, default=q.REVIEW)
    parser.add_argument('--datasets', type=Path, default=DATASETS)
    parser.add_argument('--wait', type=float, default=5.0, metavar='SEC')
    parser.add_argument('--out', type=Path)
    parser.add_argument('--json', action='store_true')
    a = parser.parse_args(argv)
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')   # card names are Chinese; a cp1252 console must not crash
    if a.action == '_fit':
        result = fit_kind(a.target, a.review, a.datasets)
        text = json.dumps(result, ensure_ascii=False, default=list)
        (a.out or status_path(a.review)).write_text(text, encoding='utf-8')
        return 0
    if a.action == 'status':
        for kind in KINDS:
            path = status_path(a.review).with_name(f'learn-{kind}.json')
            print(kind, path.read_text(encoding='utf-8') if path.exists() else 'no background fit recorded')
        held = hold_report(a.review)   # work order 86: the answers that are stored but held (hold file and state-name rule), with the reason
        print(f'HELD answers: {len(held)}' + (' (stored, not trained, no state example, no rule of the gate)' if held else ''))
        for line in held:
            print(line)
        return 0
    if a.action == 'answer' and not a.target:
        parser.error('answer needs an item ID')
    result = learn(a.review, a.target if a.action == 'answer' else None, datasets=a.datasets, background=True, wait=a.wait)
    print(json.dumps(result, ensure_ascii=False, default=list) if a.json else summary(result))
    return 0


if __name__ == '__main__':
    sys.exit(main())
