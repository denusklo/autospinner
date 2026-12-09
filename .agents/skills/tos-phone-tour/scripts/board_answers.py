"""Recent user answers for single cells of the board in front of the gate (work order 52). Read-only, no device access.

turn.ordinary() accepts a cell that is not pixel-identical to an exemplar when the user answered THIS cell on THIS
board: the answer is a validated local review answer (known_states.user_answers: page answer, evidence, no
blocked question) that
  - was given within the last WINDOW_MINUTES minutes,
  - names the same column and row (the item of the question),
  - has handling 'normal (no special rule)' and state normal or enhanced, and a rune colour, and
  - was cut from the same pixels: the saved 180x180 crop, reduced to the 90x90 cell of the capture, must pass
    the strong-pixel limits of turn.tolerant_cell_match against the live cell (a frame from another time, a
    different rune or a rune with an effect does not).
Several answers for one cell that disagree (another colour or state, or an older answer with other values than the
newest one) count as no answer.
"""
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import sys

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[3] / 'phone' / 'tools'))

WINDOW_MINUTES = 10
COLOURS = dict(water='Water', fire='Fire', wood='Wood', light='Light', dark='Dark', heart='Heart')
OK_STATES = {'normal', 'enhanced'}


def review_dir(review=None):
    import known_states
    return Path(review or os.environ.get('TOS_REVIEW') or known_states.REVIEW)


def recent(review=None, now=None, minutes=WINDOW_MINUTES):
    """[dict(col, row, colour, state, time, crop)] of validated, current, unambiguous answers for ordinary runes.

    The rules of known_states.user_answers (page answer, evidence, crop pixels, no blocked question), but a row that is
    invalid is skipped alone: an old answer whose frame file changed (found live: arena-t1/f2.png) must not hide the
    answer of this board. Raises OSError or ValueError only if the sheet itself cannot be read."""
    import known_states
    import labelled
    import learn
    import review_queue
    from review_queue import ORDINARY, BASES, HANDLING, rune_label, state_names
    review = review_dir(review)
    now = now or datetime.now(timezone.utc)
    questions = review_queue.QuestionIndex(review)
    rows, blocked = [], set()   # BLOCKED: samples with a free-text question or an answer on hold (learn-hold.json): no rule for them
    for key, r in review_queue.sheet(review).items():
        try:
            meta = review_queue.item(review, key)
            if meta['kind'] != 'cells':
                continue
            sample = labelled.sample_key(meta)
            if not questions.recognition(key, meta):
                blocked.add(sample)
                continue
            if r.get('source') != 'user' or r.get('who') != 'user' or r.get('answer'):
                continue
            if learn.is_held(r):
                blocked.add(sample)   # a held answer never opens a rule, and no older answer of the cell takes its place
                continue
            base, state, handling = (r.get(k) or '' for k in ('base', 'state', 'handling'))
            if base not in BASES or handling not in HANDLING or rune_label(base, state) != r['label']:
                continue
            labelled.require_item_evidence(review, meta, r.get('evidence'))
            png = (review / 'items' / key / 'crop.png').read_bytes()
            pixels = known_states.crop_hash(png)
            if pixels != meta['crop_hash'] or not (0 <= meta['col'] < 6 and 0 <= meta['row'] < 5):
                continue
            from rune_data import cells, frame
            if pixels != labelled.sha(tuple(cells(frame(Path(meta["files"]["pre"]), True)))[6 * meta['row'] + meta['col']].tobytes()):
                continue
            crop = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_COLOR)
            stamp = datetime.fromisoformat(r['time'] or '')
            if crop is None or crop.shape != (180, 180, 3) or stamp.utcoffset() is None:
                continue
            rows.append((sample, stamp, meta, base, tuple(sorted(state_names(state))), handling, pixels, crop))
        except (OSError, ValueError, KeyError, TypeError, cv2.error):
            continue   # this row is unusable; fail closed for its cell only
    history = {}
    for sample, stamp, meta, base, states, handling, pixels, crop in rows:
        history.setdefault(sample, {}).setdefault(stamp, []).append((meta, base, states, handling, pixels, crop))
    found = []
    for sample, versions in history.items():
        if sample in blocked:
            continue
        stamp = max(versions)
        latest = versions[stamp]
        if len({(b, s, h) for _, b, s, h, _, _ in latest}) != 1 or not timedelta(0) <= now - stamp <= timedelta(minutes=minutes):
            continue
        meta, base, states, handling, pixels, crop = latest[0]
        if handling != ORDINARY or base not in COLOURS or len(states) != 1 or states[0] not in OK_STATES:
            continue
        found.append(dict(col=meta['col'], row=meta['row'], colour=COLOURS[base], state=states[0], time=stamp, crop=crop))
    # Two answers for one cell with another colour or state: no answer.
    cells_ = {}
    for a in found:
        cells_.setdefault((a['col'], a['row']), []).append(a)
    return [a for group in cells_.values() if len({(a['colour'], a['state']) for a in group}) == 1 for a in group]


def match(answers, cell, col, row, colour, similar, states=OK_STATES):
    """The answer note for CELL (90x90 BGR tile at COL, ROW read as COLOUR; None = any colour), or None.

    SIMILAR(cell, small) is the pixel test. STATES: the answered states that count. Returns (note, colour)."""
    for a in answers:
        if (a['col'], a['row']) == (col, row) and a['state'] in states and colour in (None, a['colour']):
            small = cv2.resize(a['crop'], (90, 90), interpolation=cv2.INTER_AREA)
            if similar(cell, small):
                return (f"user answered {a['colour']}/{a['state']} for this cell at {a['time'].astimezone().isoformat(timespec='seconds')}",
                        a['colour'])
    return None
