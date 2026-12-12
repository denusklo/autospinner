"""Provisional answers of the judge model (work order 76). Never user answers.

A judge (judge.py) reads a rune that the user has not answered yet. Its answer is stored HERE, in `provisional.jsonl` next to the
review sheet, and never in `labels.csv`. That is what keeps it out of learning by construction: every reader of user answers
(learn.py, labelled.persist, retrain, state_examples, known_states, board_answers) reads labels.csv and takes rows with
who == 'user'; none of them opens this file. Only the pre-touch checks read it, through usable(), and only as far as the policy
(judge_policy.py) allows for the device class. A provisional answer is therefore never labelled data, never an exemplar and never
trains the classifier. It is listed for the user (pending()), who confirms it (confirm_form(): then it becomes a normal user answer
through the normal path) or replaces it (mark_wrong(): the moves that used it are listed for the commander).

Record (one JSON per line, one per review item; the newest judge answer replaces the older one):
  key, who 'judge:<model>', model, time, base, states, handling, confidence 0..1, reason, status
  status: provisional | confirmed | wrong | superseded
Other files in the review folder: provisional-use.jsonl (one line per use in a pre-touch check: run, turn, device class),
provisional-flagged.jsonl (the moves that used an answer the user then called wrong).
"""
import json
import math
import os
from pathlib import Path
import sys
import tempfile
import time
from datetime import datetime, timezone

import review_queue as q

STORE = 'provisional.jsonl'
USE_LOG = 'provisional-use.jsonl'
FLAGGED = 'provisional-flagged.jsonl'
STATUSES = ('provisional', 'confirmed', 'wrong', 'superseded')
RUN_ENV, TURN_ENV = 'TOS_JUDGE_RUN', 'TOS_JUDGE_TURN'


class StoreError(ValueError):
    pass


MODE_ENV = 'ASK_USER_JUDGE'


def parse_mode(text):
    """('off', 0), ('first', 0) or ('after', SECONDS) from the value of ASK_USER_JUDGE (off | first | after:SECONDS). An empty value is off;
    a value that is not one of the three raises StoreError (the callers say so and stay at off: no judge)."""
    text = (text or '').strip().lower()
    if text in ('', 'off'):
        return 'off', 0
    if text == 'first':
        return 'first', 0
    kind, _, seconds = text.partition(':')
    if kind == 'after' and seconds.replace('.', '', 1).isdigit() and 0 < float(seconds) <= 86400:
        return 'after', float(seconds)
    raise StoreError(f'{MODE_ENV} must be off, first or after:SECONDS (SECONDS from above 0 to 86400), not {text!r}')


def paths(review):
    review = Path(review)
    return review / STORE, review / USE_LOG, review / FLAGGED


# ---------------------------------------------------------------------------------------------------- the answer
def clean_answer(base, states, handling):
    """(base, [states], handling) after the state rules of work order 50 (the same as pane_answer.normalise): 'normal' means no state,
    a question-mark rune (hidden) has type unknown; the old name shield reads as blessed. Raises StoreError for anything unknown."""
    if base not in q.BASES:
        raise StoreError(f'unknown rune type {base!r}')
    if handling in ('normal',):
        handling = q.ORDINARY
    if handling not in q.HANDLING:
        raise StoreError(f'unknown handling {handling!r}')
    if not isinstance(states, (list, tuple)) or not states:
        raise StoreError('no rune state')
    names = []
    for s in states:
        s = 'blessed' if s == 'shield' else s
        if s not in q.STATES or s == 'new':
            raise StoreError(f'unknown rune state {s!r}')
        if s not in names:
            names.append(s)
    names = q.drop_normal(names)
    if 'hidden' in names:
        base = 'unknown'
    return base, [s for s in q.STATES if s in names], handling


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def make_record(key, model, answer, when=None, enemy_skill=''):
    """The record of a judge ANSWER (judge.py: base, states, handling, confidence, reason) for the review item KEY. ENEMY_SKILL: the text the
    judge was told besides the pictures; it is stored so that the user sees it when confirming (work order 76 round 2)."""
    base, states, handling = clean_answer(answer.get('base'), answer.get('states'), answer.get('handling'))
    confidence = answer.get('confidence')
    if isinstance(confidence, bool) or not isinstance(confidence, (int, float)) or not math.isfinite(confidence) or not 0 <= confidence <= 1:
        raise StoreError('the confidence must be a number from 0 to 1')
    return dict(key=key, who='judge:' + model, model=model, time=when or timestamp(), base=base, states=states, handling=handling,
                confidence=float(confidence), reason=str(answer.get('reason') or '')[:600], status='provisional',
                enemy_skill=str(enemy_skill or '').strip()[:3000])


def label_of(record):
    return q.rune_label(record['base'], ';'.join(record['states']))


def same_answer(record, row):
    """True when the user ROW (a labels.csv row) says what the judge RECORD says: type, the states (merged names read alike), handling."""
    states = q.canonical_states(q.state_names(row.get('state') or ''))
    return (row.get('base') == record['base'] and set(states) == set(q.canonical_states(record['states']))
            and row.get('handling') == record['handling'])


# ---------------------------------------------------------------------------------------------------- the file
def _valid(record):
    if not isinstance(record, dict) or record.get('status') not in STATUSES or not isinstance(record.get('key'), str):
        raise StoreError('not a provisional record')
    clean = dict(record)
    base, states, handling = clean_answer(record.get('base'), record.get('states'), record.get('handling'))
    if (base, states, handling) != (record['base'], list(record['states']), record['handling']):
        raise StoreError('record is not in its canonical form')
    if not str(record.get('who', '')).startswith('judge:') or record['who'] != 'judge:' + str(record.get('model')):
        raise StoreError('who must be judge:<model>')
    if datetime.fromisoformat(record.get('time') or '').utcoffset() is None:
        raise StoreError('the time needs an offset')
    c = record.get('confidence')
    if isinstance(c, bool) or not isinstance(c, (int, float)) or not math.isfinite(c) or not 0 <= c <= 1:
        raise StoreError('bad confidence')
    return clean


def load(review, skipped=None):
    """{item key: record}. A line that is not a valid record is skipped alone (appended to SKIPPED as text), never trusted."""
    path = paths(review)[0]
    records = {}
    if not path.is_file():
        return records
    for number, line in enumerate(path.read_text(encoding='utf-8').splitlines(), 1):
        if not line.strip():
            continue
        try:
            records_ = _valid(json.loads(line))
            records[records_['key']] = records_
        except (ValueError, TypeError, KeyError) as error:
            if skipped is not None:
                skipped.append(f'{path.name} line {number}: {error}')
    return records


def _locked(review, update):
    review = q.store(review)
    review.mkdir(parents=True, exist_ok=True)
    lock = review / 'provisional.lock'
    try:
        if time.time() - lock.stat().st_mtime > 60:   # a lock left by a killed process
            lock.unlink()
    except OSError:
        pass
    end = time.monotonic() + 10
    while True:
        try:
            with lock.open('x'):
                break
        except FileExistsError:
            if time.monotonic() > end:
                raise StoreError('the provisional store is locked by another process')
            time.sleep(0.05)
    try:
        rows = load(review)
        result = update(rows)
        path = paths(review)[0]
        with tempfile.NamedTemporaryFile(mode='w', dir=review, encoding='utf-8', newline='\n', delete=False) as tmp:
            for record in rows.values():
                tmp.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + '\n')
        for attempt in range(100):
            try:
                os.replace(tmp.name, path)
                break
            except PermissionError:
                if attempt == 99:
                    raise
                time.sleep(0.02)
        return result
    finally:
        lock.unlink()


def put(review, record):
    """Store (replace) the provisional answer of one item. The item must be a rune question without free text. Work order 76 round 2: a verdict
    of the user is final. An item whose answer the user called wrong, or that the user answered, takes no new provisional answer (StoreError):
    the judge cannot bring a rejected answer back, not even from its cache."""
    record = _valid(record)
    meta = q.item(review, record['key'])
    if meta['kind'] != 'cells' or q.QuestionIndex(review).prompt(record['key'], meta):
        raise StoreError('a provisional answer exists only for a plain rune question')
    if user_row(review, record['key']) is not None:
        raise StoreError('the user has answered this item')
    why = pixel_block(review, record['key'], record)
    if why:
        raise StoreError(why)

    def add(rows):
        old = rows.get(record['key'])
        if old and old['status'] in ('wrong', 'confirmed'):
            raise StoreError(f'the user already settled the judge answer of this item ({old["status"]}); it takes no new one')
        rows[record['key']] = record
    return _locked(review, add)


def cell_of(meta):
    """(run folder, column, row) of a rune question of the review queue, or None (a card, a decision, a question without a run). Work order 79 round 3
    (review 79 round 2 M1): the same cell of the same run folder is, as a strict refusal, the same rune on another capture of the board."""
    if not isinstance(meta, dict) or meta.get('kind') != 'cells' or not meta.get('run') or meta.get('col') is None or meta.get('row') is None:
        return None
    return meta['run'], meta['col'], meta['row']


def user_answered(row):
    """True for a row of the label sheet that the USER wrote about a rune item: a rune answer (any state, any handling, held or not) or a free-text answer."""
    return bool(row and row.get('who') == 'user' and (row.get('label') or row.get('answer')))


def pixel_block(review, key, record=None):
    """Why the item KEY takes no provisional answer because of the PIXELS of its crop (work order 79, review 76 round 2 M1), or ''. The refusal of
    work order 76 round 2 reads the record of the item; the answer cache reads the crop hash. A new question for the same rune on a new capture is
    another item with the same pixels, so it would have got the rejected answer back. Two rules, both on the pixels:
      - the user answered another item with the same crop pixels (a rune answer of the user): that answer covers these pixels, the judge is not needed;
      - the user called a judge answer WRONG for an item with the same crop pixels (status wrong), and RECORD (when given) says the same type and
        states again: a rejected answer does not come back. (Without RECORD only the first rule is checked, so that no model call is made for the
        first case.)"""
    try:
        meta = q.item(review, key)
        pixels = meta.get('crop_hash')
    except (OSError, ValueError, KeyError):
        return ''
    if not pixels:
        return ''
    mine = cell_of(meta)
    rows = q.sheet(review)
    for other, row in rows.items():
        if other == key or not user_answered(row):
            continue
        try:
            other_meta = q.item(review, other)
            if row.get('label') and not row.get('answer') and other_meta.get('crop_hash') == pixels:
                return f'the user answered the same pixels (item {other[:12]}): that answer covers them'
            if mine and cell_of(other_meta) == mine:   # round 3: the same cell of the same run, in any order of time and with any pixels
                return f'the user answered this cell of this run (item {other[:12]}): the user decides, the judge is not asked'
        except (OSError, ValueError, KeyError):
            continue
    if record is not None:
        for other, old in load(review).items():
            if other == key or old['status'] != 'wrong' or (old['base'], old['states']) != (record['base'], record['states']):
                continue
            try:
                other_meta = q.item(review, other)
                if other_meta.get('crop_hash') == pixels or (mine and cell_of(other_meta) == mine):
                    return f'the user called this answer ({label_of(old)}) wrong for the same pixels or the same cell of this run (item {other[:12]}); a rejected answer does not come back'
            except (OSError, ValueError, KeyError):
                continue
    return ''


def set_status(review, key, status, **extra):
    if status not in STATUSES:
        raise StoreError(f'unknown status {status}')

    def change(rows):
        if key not in rows:
            return None
        rows[key] = dict(rows[key], status=status, status_time=timestamp(), **extra)
        return rows[key]
    return _locked(review, change)


# ---------------------------------------------------------------------------------------------------- user view
def user_row(review, key, rows=None):
    """The saved USER answer of an item (labels.csv, who user, a rune answer) or None. ROWS: the sheet, when the caller has read it."""
    row = (q.sheet(review) if rows is None else rows).get(key)
    if row and row.get('who') == 'user' and row.get('source') == 'user' and row.get('label') and not row.get('answer'):
        return row
    return None


def pending(review):
    """[record] of the provisional answers the user has not settled: status provisional and no user answer for the item yet."""
    out = []
    rows = q.sheet(review)
    for key, record in load(review).items():
        if record['status'] == 'provisional' and user_row(review, key, rows) is None:
            out.append(record)
    return sorted(out, key=lambda r: (r['time'], r['key']))


def describe(review, record):
    """What the confirm views show: the record, its crop file, the frame, the cell and the number of uses so far."""
    meta = q.item(review, record['key'])
    return dict(record, crop=str(Path(review) / 'items' / record['key'] / 'crop.png'), frame=meta['files'].get('pre', ''),
                col=meta.get('col'), row=meta.get('row'), label=label_of(record), uses=len(uses(review, record['key'])),
                enemy_skill=record.get('enemy_skill', ''), stamp=record['time'])


CHANNELS = ('pane', 'page', 'terminal')   # the places where the user themselves confirms (the pi pane, the review page, a terminal)


def confirm_form(record, channel='', remark=''):
    """The pane_answer payload (key, base, states, handling, remarks) that stores this answer as the USER's answer. The caller runs
    pane_answer.save, the normal path: human_label, then learn.py. Only the user's 'correct' reaches here; the channel is written into the remark."""
    return dict(key=record['key'], base=record['base'], states=list(record['states']), handling=record['handling'],
                remarks=remark or f'confirmed by the user in the {channel or "unknown channel"}: judge answer of {record["model"]} (confidence {record["confidence"]:.2f})')


def check_stamp(record, stamp):
    """The verdict must be about the judge answer that the user saw: STAMP is the time of that record. Raises StoreError otherwise."""
    if not stamp or stamp != record['time']:
        raise StoreError('The judge answer changed (or the verdict has no stamp): look at the answer again before you confirm it.')


# ---------------------------------------------------------------------------------------------------- uses
def context(run=None, turn=None):
    return dict(run=str(run or os.environ.get(RUN_ENV) or os.getcwd()), turn=str(turn or os.environ.get(TURN_ENV) or ''))


def _append(review, name, line):
    """Append one JSON line to a log file of the review folder. Under the eval marker the real store is not written: the line goes to
    a file in the temp folder instead (the caller also prints it)."""
    path = Path(review) / name
    try:
        q.store(review)
    except q.SandboxRefused:
        path = Path(tempfile.gettempdir()) / ('tos-judge-' + name)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('a', encoding='utf-8') as out:
            out.write(json.dumps(line, ensure_ascii=False, sort_keys=True) + '\n')
    except OSError as error:
        print(f'warning: could not log the use of a provisional answer to {path}: {error}', file=sys.stderr)
    return path


def log_use(review, record, klass, what, where=None):
    """Log and print ONE line for a use of a provisional answer in a pre-touch check. Returns the printed line."""
    where = where or context()
    line = (f'PROVISIONAL judge answer used ({klass}): item {record["key"][:12]} {label_of(record)} / {record["handling"]} by {record["model"]} '
            f'confidence {record["confidence"]:.2f}, NOT confirmed by the user; {what}')
    print(line, file=sys.stderr, flush=True)
    _append(review, USE_LOG, dict(time=timestamp(), key=record['key'], model=record['model'], confidence=record['confidence'],
                                  device_class=klass, what=what, run=where['run'], turn=where['turn'], answer=label_of(record),
                                  handling=record['handling']))
    return line


def uses(review, key=None):
    path = paths(review)[1]
    out = []
    if path.is_file():
        for line in path.read_text(encoding='utf-8').splitlines():
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict) and (key is None or row.get('key') == key):
                out.append(row)
    return out


def flagged(review):
    path = paths(review)[2]
    return [json.loads(x) for x in path.read_text(encoding='utf-8').splitlines() if x.strip()] if path.is_file() else []


def mark_wrong(review, key, user=None):
    """The user says the judge was wrong: the answer stops counting at once, and every move that used it is written to the flagged
    list (run folder, turn) for the commander. USER: the user's answer (a dict) when known. Returns the list of flagged uses."""
    record = set_status(review, key, 'wrong')
    if record is None:
        return []
    hits = []
    done = {(f.get('key'), f.get('used_at')) for f in flagged(review)}
    # Work order 79 round 2 (review 79 M2): "wrong" is about the rune, not about one capture. A sibling record (another item with the same crop pixels
    # and the same type and states, asked on another capture of the unchanged board) is the same answer: it stops too, and its uses are flagged.
    for other in [key] + siblings(review, key, record):
        if other != key:
            old = set_status(review, other, 'wrong')
            if old is None:
                continue
        for use in uses(review, other):
            if (other, use.get('time')) in done:
                continue   # a use is flagged once
            done.add((other, use.get('time')))
            hits.append(use)
            _append(review, FLAGGED, dict(flagged=timestamp(), key=other, run=use.get('run'), turn=use.get('turn'), used_at=use.get('time'),
                                           device_class=use.get('device_class'), judge_answer=label_of(record), judge_handling=record['handling'],
                                           judge_model=record['model'], judge_confidence=record['confidence'], user_answer=user or None))
    if hits:
        print(f'{len(hits)} move(s) used the wrong provisional answer {key[:12]}: listed in {paths(review)[2]}', file=sys.stderr)
    return hits


def _pixels(review, key):
    try:
        return q.item(review, key).get('crop_hash') or None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def same_rune(review, key, other):
    """True when the items KEY and OTHER are, as a strict rule, the same rune on two captures: the same crop pixels, or the same cell of the same run folder."""
    try:
        a, b = q.item(review, key), q.item(review, other)
    except (OSError, ValueError, KeyError, TypeError):
        return False
    return bool((a.get('crop_hash') and a.get('crop_hash') == b.get('crop_hash')) or (cell_of(a) and cell_of(a) == cell_of(b)))


def siblings(review, key, record=None):
    """Keys of the OTHER provisional records (status provisional) for the same rune (same_rune) with the same type and states."""
    record = record or load(review).get(key)
    if record is None:
        return []
    return [other for other, old in load(review).items()
            if other != key and old['status'] == 'provisional' and (old['base'], old['states']) == (record['base'], record['states']) and same_rune(review, key, other)]


def reconcile(review, key, row):
    """Called by review_queue.human_label after the USER saved a rune answer ROW for item KEY: a judge answer for it is settled.
    The same answer: confirmed. Another one: wrong (the moves that used it are flagged). Returns the new status or None.
    Work order 79 round 2 and 3 (review 79): the records for the same rune on another capture (same_rune) are settled by the same answer: the same
    answer confirms them, another one stops them (and flags their uses). The own record is settled FIRST, so that no use is flagged twice."""
    record = load(review).get(key)
    user = dict(base=row.get('base'), state=row.get('state'), handling=row.get('handling'))
    result = None
    if record is not None and record['status'] == 'provisional':
        if same_answer(record, row):
            set_status(review, key, 'confirmed')
            result = 'confirmed'
        else:
            mark_wrong(review, key, user=user)
            result = 'wrong'
    for other, old in load(review).items():
        if other != key and old['status'] == 'provisional' and same_rune(review, key, other):
            if same_answer(old, row):
                set_status(review, other, 'confirmed')   # it no longer waits in `pending` for a rune that the user answered
            else:
                mark_wrong(review, other, user=user)
    return result


# ---------------------------------------------------------------------------------------------------- the pre-touch view
def decide(review, record, policy, klass):
    """(True, '') when the provisional RECORD may count like a user answer on a device of class KLASS: judge_policy.decide (device class, model, threshold,
    states) and, when the class says `reader_colour` (the real phone), the colour that the judge names must be the colour that the reader sees in the
    crop of the item (cell_colour.py). A cell without a readable colour, or another colour, does not count: the form stays with the user."""
    import judge_policy
    ok, why = judge_policy.decide(record, policy, klass)
    if not ok:
        return ok, why
    if policy['classes'][klass].get('reader_colour'):
        import cell_colour
        import cv2
        crop = cv2.imread(str(Path(review) / 'items' / record['key'] / 'crop.png'))
        seen = cell_colour.colour_of(crop)
        if seen is None:
            return False, 'the reader sees no clear colour in this cell, so the judge colour cannot be checked'
        if seen != record['base']:
            return False, f'the judge says {record["base"]} but the reader sees {seen} in this cell'
    return True, ''


def usable(review, policy, klass):
    """[(record, row)]: provisional answers that the POLICY lets count like a user answer on a device of class KLASS. ROW is shaped
    like a labels.csv row (so the pre-touch readers can validate it like one) and carries _provisional = the record, who judge:<model>,
    source 'judge'. An item with a user answer, a wrong / confirmed answer, or a record that does not pass the policy is left out."""
    import judge_policy
    out = []
    rows = index = None
    everything = load(review)
    rejected, rejected_cells = set(), set()
    for k, r in everything.items():
        if r['status'] == 'wrong':
            rejected.add((_pixels(review, k), r['base'], tuple(r['states'])))
            try:
                rejected_cells.add((cell_of(q.item(review, k)), r['base'], tuple(r['states'])))
            except (OSError, ValueError, KeyError, TypeError):
                pass
    for key, record in everything.items():
        if record['status'] != 'provisional':
            continue
        try:
            mine = cell_of(q.item(review, key))
        except (OSError, ValueError, KeyError, TypeError):
            mine = None
        if (_pixels(review, key), record['base'], tuple(record['states'])) in rejected or (mine and (mine, record['base'], tuple(record['states'])) in rejected_cells):   # work order 79 round 2 (review 79 M2): rejected for the same pixels
            continue
        ok, _ = decide(review, record, policy, klass)
        if not ok:
            continue
        if rows is None:   # read the sheet and the questions once, and only when a record passes the policy
            rows, index = q.sheet(review), q.QuestionIndex(review)
        try:
            meta = q.item(review, key)
            if meta['kind'] != 'cells' or index.prompt(key, meta) or user_row(review, key, rows) is not None:
                continue
            row = dict(id=key, label=label_of(record), source='judge', who=record['who'], time=record['time'], base=record['base'],
                       state=';'.join(record['states']), handling=record['handling'], answer='', remarks='', extra='',
                       evidence=meta['files']['pre'], _provisional=record)
        except (OSError, ValueError, KeyError, TypeError):
            continue
        out.append((record, row))
    return out


def provisional_entries(review, entries, provisional, portable=()):
    """[(key, row)] of the PROVISIONAL (record, row) pairs (usable()) to read next to ENTRIES, the (key, row) pairs of the review sheet.
    Only for a cell that has no user answer in ENTRIES and none in PORTABLE (the portable labelled rows, by sample key): a user answer
    always wins, and a user answer that is invalid or held blocks the cell for the judge answer too (the callers block that sample).
    Work order 79 round 2 (review 79 M1), a strict refusal that does not look at the kind of the user's answer: a provisional answer is also left
    out (with one line) when the user answered, in ANY way (any state, any handling, held or not), a rune with the same crop pixels, or the same
    cell (column, row) later than the judge answered. The user's later look at the cell decides, never the older judge answer.
    Round 3 (review 79 round 2 M1), also in any ORDER of time and with any pixels: the same cell of the same run folder (a second capture of the board)
    with a user row of any kind, a free-text answer included. Strict: the turn then stops as it did before the judge."""
    import labelled
    from datetime import datetime
    have = set(portable)
    pixels, cells_, run_cells = set(), {}, set()
    for key, row in entries:
        if not user_answered(row):
            continue
        try:
            meta = q.item(review, key)
            if meta.get('kind') != 'cells':   # a card name given at a grid position says nothing about a rune cell
                continue
            if cell_of(meta):
                run_cells.add(cell_of(meta))   # round 3: any user row for the cell (also free text, also on hold) of this run
            if row.get('source') == 'user' and row.get('label') and not row.get('answer'):
                have.add(labelled.sample_key(meta))
                pixels.add(meta.get('crop_hash'))
                when = datetime.fromisoformat(row.get('time') or '')
                if when.utcoffset() is None:
                    when = when.replace(tzinfo=timezone.utc)
                cells_.setdefault((meta.get('col'), meta.get('row')), []).append(when)
        except (OSError, ValueError, KeyError, TypeError):
            continue
    out = []
    for record, row in provisional:
        try:
            meta = q.item(review, row['id'])
            sample = labelled.sample_key(meta)
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if sample in have:
            continue
        try:
            judged = datetime.fromisoformat(record['time'])
        except (ValueError, TypeError, KeyError):
            continue
        later = [t for t in cells_.get((meta.get('col'), meta.get('row')), ()) if t > judged]
        if (meta.get('crop_hash') and meta.get('crop_hash') in pixels) or later or (cell_of(meta) and cell_of(meta) in run_cells):
            print(f'PROVISIONAL judge answer {row["id"][:12]} ({label_of(record)}) dropped: the user answered the same pixels, the same cell later, or '
                  f'this cell of this run; the answer of the user decides', file=sys.stderr)
            continue
        out.append((row['id'], row))
    return out


def current(review, env=None, path=None, serial=None):
    """usable() for this process: the device class (SERIAL: the device that gets the input, see judge_policy.device_class), the policy file.
    A broken policy counts nothing."""
    import judge_policy
    if not paths(review)[0].is_file():
        return [], judge_policy.device_class(env, serial)
    policy, klass, error = judge_policy.effective(None, path, env, serial)
    if policy is None:
        print(f'warning: provisional judge answers are not used: {error}', file=sys.stderr)
        return [], klass
    return usable(review, policy, klass), klass
