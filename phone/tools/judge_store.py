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

Work order 145 (issue #123): a second SOURCE of a provisional record, the phone app. It is the word of the user about ONE cell of ONE frame, given
under play (design DESIGN-EDITOR-20261225, sections 4.1 to 4.4). It is provisional for the same reasons as a judge answer: it trains nothing and is no
exemplar until the user confirms it on the PC (pane, page or terminal).
  Record of the app: key, who 'app', time, base, states, handling, status, session (the session folder of the service that took the answer),
  session_frame (the frame as that service names it), cell ('col,row'). It has NO model and NO confidence; a record with who 'app' and one of them is not valid.
  What counts: judge_policy.decide_source (the entry `sources.app` of judge-policy.json: device class, one state of its list, the ordinary handling, a colour),
  without the colour test of the reader. Without the entry it counts nothing. The entry ships CLOSED (`open: false`, decision of the commander of 2026-12-25
  after the table of work order 136): then a record of the app counts for nothing at the gate on any device class, and is stored for the confirm on the PC only.
  Scope: ONLY the cell and the board of the answer. provisional_entries gives such a record to the reader of ONE board (rule b, board_answers.recent: the cell,
  the pixels of the saved crop and the unchanged board) and NEVER to the store-wide reader (known_states.KnownStates: equal pixels on every later board, the
  kind of a state, a handling). So it opens no kind, no handling and no pixels of another board.
  Order: a record of the app replaces a provisional judge record of the same item; a judge record never replaces a record of the app, and the judge is not
  asked about such an item (pixel_block). A user answer wins over both (the same refusals as for a judge record). `wrong` and `confirmed` are final for an item,
  for both sources. withdraw_app (the user takes the answer back in the app) sets `wrong` with the note 'by the user in the app'.

Review 145 round 2, M1 (decision of the commander, the strict way): THE WORD OF THE USER IN THE APP STOPS A JUDGE ANSWER THAT SAYS SOMETHING ELSE.
  A provisional judge record does not count (decide, and so usable: rule b, the store-wide cover of KnownStates, and the verdict of the ask flow) while a
  record of the app exists for THE SAME RUNE (same_rune: the same cell on the unchanged board, also on another capture = another item) that was not
  withdrawn in the app and that names another type, other states or another handling (app_against). This does not read the policy entry: an answer of the
  app can OPEN nothing while the entry is closed, but it can always STOP the judge. The cell is then asked again. A record of the app that says what the
  judge says does not stop THAT record (round 3: it can stop another judge record for the rune, and that one then speaks against this one, see
  below); with no record of the app in the store each judge record is decided exactly as before. Stricter than the decision asked, on the refusing
  side only: the same holds for an item with the same crop pixels (same_input), because the store-wide cover reads pixels; a frame that cannot be
  compared stops the judge; and only a withdraw IN THE APP lifts the stop (a `wrong` verdict on the PC for the answer of the app does not make the judge
  right: the stop stays until the user answers or confirms on the PC).

Review 145 round 3, N1 (decision of the commander, the strict way): A STOP NEVER REMOVES A WITNESS.
  The two readers use the list of usable() for two things: to find an ANSWER, and to find answers that DISAGREE (board_answers.recent: two answers for
  one cell with another colour or state give no answer; known_states.KnownStates: of two provisional answers that disagree the older one stays, and a
  state with two handlings has no rule). A record that a rule of review 145 takes out of the list (a judge record that the app stops; a record of the
  app while no device is known) is no answer, but before review 145 (head e2561de) it was IN the list, so it also spoke against the other records.
  The readers cannot be told "this one is a witness only" (they are not changed by this order), so the store does the work of the witness itself:
    listed()   the list as it was at e2561de: each provisional record that may count when it is looked at alone (base_decide: policy, reader colour);
    stopped()  {item: reason} of the listed records that are NO ANSWER: the stopped ones, and EVERY listed record that a stopped one can speak against
               in a reader (_meets), and every record that such a record can speak against, and so on (the whole group goes: a record that leaves the
               list must not let a third one count that it kept out before);
    usable()   listed() without stopped(). decide() says the same for one record (the verdict of the ask flow), and then asks the mark guard
               (work order 148 round 2; the two readers ask the guard themselves and keep a refused record as a witness: see decide).
  _meets is wider than each reader, never narrower: the same cell POSITION with another answer (on any board: the board test of rule b is a function of
  the caller, and its 10-minute window has no board test), the same crop pixels with another answer, the same states with another handling (the kind
  of a state is store-wide), the same capture and cell. So for every store: the cells that open are a SUBSET of the cells that opened at e2561de, and
  a store with no record of the app is decided exactly as at e2561de (stopped() is empty). The price is on the refusing side: while a stopped judge
  answer waits for the user, the judge answers that it can speak against count for nothing, also on another board. The user ends it on the PC: a
  verdict for the stopped answer (it is no longer in the list then, as at e2561de), or an answer.
  One reading is not kept, and no caller asks it: KnownStates.kind_handling('normal'). The reader has no disagreement check for the state `normal`, so a
  judge answer `<type> normal` with another handling made the kind that a USER answer gave ambiguous; when it is stopped, the kind is the handling of
  the user answer again. The store has no say about a user answer.
"""
import re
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
APP = 'app'                              # `who` of a record that the phone app made (work order 145)
APP_NOTE = 'by the user in the app'      # the note of a record that withdraw_app set to `wrong`
APP_CELL = re.compile(r'[0-5],[0-4]')
# The gate reader board_answers.match (not changed by work order 145) formats `model` and `confidence` of a provisional record into the note of rule b. A record
# of the app has neither. The VIEW that the readers get (usable) carries this text and not-a-number, so that the note names the app and no reader can take a
# number from it (every comparison with not-a-number is false).
APP_SHOWN = 'app (the answer of the user in the phone app; no judge model)'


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


def is_app(record):
    """True for a record of the phone app (who 'app'); every other record is a judge record."""
    return isinstance(record, dict) and record.get('who') == APP


def kind_text(record):
    """'app answer' or 'judge answer': the words that the lines of this module use for a record."""
    return 'app answer' if is_app(record) else 'judge answer'


def _origin(value, name):
    """VALUE as the text of an origin field of an app record (the session folder, the frame): a text of 1 to 300 characters without a control character."""
    if not isinstance(value, str) or not value.strip() or len(value) > 300 or value != value.strip() or any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise StoreError(f'a record of the app needs {name}: a text of 1 to 300 characters, no control character, no space at its ends')
    return value


def origin_text(record):
    """'session folder S, frame F, cell C,R' of a record of the app: where the answer came from (the confirm views, the remark, the use line)."""
    return f'session folder {record["session"]}, frame {record["session_frame"]}, cell {record["cell"]}'


def make_app_record(key, answer, session, frame, cell, when=None):
    """The record of an answer that the user gave in the PHONE APP for the review item KEY (work order 145). ANSWER: base, states, handling (the same clean
    form as a judge answer; nothing else is read from it). SESSION: the session folder of the service that took the answer; FRAME: the frame as that service
    names it; CELL: (col, row) or 'col,row', the cell that the service asked about (put() refuses a record whose cell is not the cell of the item).
    The record has who 'app', no model and no confidence."""
    base, states, handling = clean_answer(answer.get('base'), answer.get('states'), answer.get('handling'))
    if isinstance(cell, (tuple, list)) and len(cell) == 2 and all(isinstance(n, int) and not isinstance(n, bool) for n in cell):
        cell = f'{cell[0]},{cell[1]}'
    if not isinstance(cell, str) or not APP_CELL.fullmatch(cell):
        raise StoreError('a record of the app needs its cell: col,row with col 0 to 5 and row 0 to 4')
    return dict(key=key, who=APP, time=when or timestamp(), base=base, states=states, handling=handling, status='provisional',
                session=_origin(session, 'the session folder'), session_frame=_origin(frame, 'the frame'), cell=cell)


def label_of(record):
    return q.rune_label(record['base'], ';'.join(record['states']))


def answer_of(record):
    """(type, states, handling) of a record: what it says. Two records say the same only when all three are equal (records are stored in the canonical form)."""
    return record['base'], list(record['states']), record['handling']


def withdrawn_in_app(record):
    """True for a record of the app that the user took back IN THE APP: withdraw_app set it to `wrong` with the note APP_NOTE, or the sibling pass of such a
    withdraw did (the same answer for the same rune on another capture: its note ends with APP_NOTE). A `wrong` verdict on the PC is not a withdraw."""
    return is_app(record) and record.get('status') == 'wrong' and str(record.get('note') or '').endswith(APP_NOTE)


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
    if is_app(record):   # work order 145: the word of the user in the phone app. No model and no confidence: a record that claims both sources is not valid
        if 'model' in record or 'confidence' in record:
            raise StoreError('a record of the app has no model and no confidence')
        _origin(record.get('session'), 'the session folder')
        _origin(record.get('session_frame'), 'the frame')
        if not isinstance(record.get('cell'), str) or not APP_CELL.fullmatch(record['cell']):
            raise StoreError('a record of the app needs its cell: col,row')
        if datetime.fromisoformat(record.get('time') or '').utcoffset() is None:
            raise StoreError('the time needs an offset')
        return clean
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
    the judge cannot bring a rejected answer back, not even from its cache.
    Work order 145: a record of the app (make_app_record) is stored by the same rules (a user answer wins: the same refusals; `wrong` and `confirmed` are
    final, also after a withdraw in the app). It replaces a provisional judge record of the item. A judge record never replaces a record of the app. The cell
    of the record must be the cell of the item. When the replaced record (of the judge, or an older one of the app) said ANOTHER answer (type, states or
    handling), the moves that used it are written to the flagged list at once (_flag_replaced): the older record is gone after this call, and the word of
    the user in the app contradicts what those moves used. (A judge record that replaces a judge record: as before, nothing is flagged.)
    Review 145 L5: a confirm names the answer that the user saw by its time stamp alone (check_stamp). So a record of the app that replaces a record with
    the SAME time stamp and another source or another answer is refused: with a coarse clock of the caller a "correct" for the older answer would confirm
    the newer one, which the user did not see."""
    record = _valid(record)
    meta = q.item(review, record['key'])
    if meta['kind'] != 'cells' or q.QuestionIndex(review).prompt(record['key'], meta):
        raise StoreError('a provisional answer exists only for a plain rune question')
    if is_app(record) and record['cell'] != f'{meta.get("col")},{meta.get("row")}':
        raise StoreError(f'the record of the app names the cell {record["cell"]}, but the item is the cell {meta.get("col")},{meta.get("row")}')
    if user_row(review, record['key']) is not None:
        raise StoreError('the user has answered this item')
    why = pixel_block(review, record['key'], record)
    if why:
        raise StoreError(why)

    replaced = []

    def add(rows):
        old = rows.get(record['key'])
        if old and old['status'] in ('wrong', 'confirmed'):
            raise StoreError(f'the user already settled the {kind_text(old)} of this item ({old["status"]}); it takes no new one')
        if old and is_app(old) and not is_app(record):
            raise StoreError('the user answered this item in the phone app: a judge answer does not replace the answer of the app')
        if old and is_app(record) and old['time'] == record['time'] and (old['who'], answer_of(old)) != (record['who'], answer_of(record)):
            raise StoreError('the answer of the app has the time stamp of the answer that it replaces: a confirm names an answer by its time stamp, so two '
                             'answers of one item never share one (make_app_record without `when` takes the clock of the PC)')
        if old and is_app(record):
            replaced.append(old)
        rows[record['key']] = record
    result = _locked(review, add)
    for old in replaced:
        if (old['base'], old['states'], old['handling']) != (record['base'], record['states'], record['handling']):
            _flag_replaced(review, old, record)
    return result


def user_answered(row):
    """True for a row of the label sheet that the USER wrote about a rune item: a rune answer (any state, any handling, held or not) or a free-text answer."""
    return bool(row and row.get('who') == 'user' and (row.get('label') or row.get('answer')))


# ---------------------------------------------------------------------------------------------------- THE identity rule (work order 79 round 4)
_DIGESTS = {}
_BOARDS = {}   # (frame path, mtime, size, other path, mtime, size) -> bool: the unchanged-board test of two frames


def _stat(path):
    st = Path(path).stat()
    return str(path), st.st_mtime_ns, st.st_size


def _digest(path):
    """sha256 of a frame file, kept per (path, mtime, size)."""
    key = _stat(path)
    if key not in _DIGESTS:
        from rune_data import digest
        _DIGESTS[key] = digest(Path(path))
    return _DIGESTS[key]


_SKIPS = {}   # (frame path, mtime, size) -> the cells that rule b of turn.py leaves out of the board test
MIN_COMPARED = 12   # fewer compared cells are no board test: "cannot be compared" (refuses, settles nothing)


def skipped_cells(path):
    """The cells of the frame at PATH that the unchanged-board test does not compare because they animate, as rule b of turn.py does not compare them
    (work order 79 round 7). Built from PURE PICTURE READERS only, which read pixels and never an answer store: `marks.analyse` (GO, END, Pandora skulls,
    no-entry sign, lock glow, position brackets) and `state_kinds.recognise` (sticky glow, shot row, shield, crystal, iced). It must not call
    `turn.mark_info`, `require_answered`, `special_cells.*_answered`, `PreTouch`, `KnownStates` or this module: those read the answers, and the answers read
    this test again (round 6: an unbounded loop). The test `SkipFromPictureReadersOnly` checks on the saved frames that this set covers what `turn.mark_info` skips
    (its `exempt`, `plain` and `soft` cells). One addition to what rule b skips, measured on the real GO and END boards of 2026-12-12 (sat-1212 096 to 098):
    the sparks of GO and END spill into their 8 neighbours, which fail the pixel test, so those neighbours are left out too.
    Raises ValueError when the frame cannot be read or the readers fail on it."""
    key = _stat(path)
    if key not in _SKIPS:
        import cv2
        scripts = Path(__file__).resolve().parents[2] / '.agents' / 'skills' / 'tos-phone-tour' / 'scripts'
        if str(scripts) not in sys.path:
            sys.path.insert(0, str(scripts))
        import marks
        import state_kinds
        image = cv2.imread(str(path))
        if image is None or image.shape not in ((1170, 540, 3), (2340, 1080, 3)):
            raise ValueError(f'{Path(path).name} is not a board frame')
        half = cv2.resize(image, (540, 1170), interpolation=cv2.INTER_AREA) if image.shape[0] == 2340 else image
        try:
            found = marks.analyse(half)
            seen = state_kinds.recognise(half).cells
        except Exception as error:   # a reader error: this frame cannot be compared
            raise ValueError(f'the marks of {Path(path).name} cannot be read: {error}') from error
        out = set(found.skulls) | set(found.noentry) | set(found.locked) | set(found.position) | set(seen)
        for cell in (found.go, found.end):
            if cell:
                out.add(tuple(cell))
                out |= {(cell[0] + dx, cell[1] + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if 0 <= cell[0] + dx < 6 and 0 <= cell[1] + dy < 5}
        _SKIPS[key] = frozenset(out)
    return _SKIPS[key]


def same_board_frames(path_a, path_b, cell=(0, 0)):
    """True when the frames A and B show the same board: the cells of A pass the unchanged-board test of work order 57 against the frame B
    (`board_answers.same_board` with `turn.answer_pixels`, the function and the limits that rule b of turn.py uses, nothing added). The cells that are not
    compared are the cell in question (a special rune may look different on two captures) and `skipped_cells` of both frames (the animating cells that rule b skips,
    built from picture readers only, see there). `same_board` always compares its `first` cell, so `first` is a cell that is not skipped; fewer than MIN_COMPARED compared cells is no board
    test (a board of 30 iced runes would match any board at one cell). Raises OSError / ValueError when a frame cannot be read or compared (both frames
    are decoded here, so that either error raises)."""
    key = _stat(path_a) + _stat(path_b) + tuple(cell)
    if key not in _BOARDS:
        import cv2
        scripts = Path(__file__).resolve().parents[2] / '.agents' / 'skills' / 'tos-phone-tour' / 'scripts'
        if str(scripts) not in sys.path:
            sys.path.insert(0, str(scripts))
        import board_answers
        import turn
        from rune_data import cells, frame
        skip = set(skipped_cells(path_a)) | set(skipped_cells(path_b)) | {tuple(cell)}
        left = [(x, y) for y in range(5) for x in range(6) if (x, y) not in skip]
        if len(left) < MIN_COMPARED:
            raise ValueError(f'only {len(left)} cells can be compared')
        board = [cv2.resize(c, (90, 90), interpolation=cv2.INTER_AREA) for c in cells(frame(Path(path_a), True))]
        if len(board) != 30:
            raise ValueError('not a board')
        first = left[0]   # same_board always compares its `first` cell: name one that is not skipped
        _BOARDS[key] = bool(board_answers.same_board(board, dict(files=dict(pre=str(path_b)), col=first[0], row=first[1]),
                                                     lambda c, saved, bottom=False: turn.answer_pixels(c, saved, bottom), {}, skip=skip))
    return _BOARDS[key]


def same_rune(review, key, other, unreadable=False):
    """THE identity of a rune on two questions (work order 79 round 4; the only one, used by every rule below): the items KEY and OTHER are about THE SAME
    RUNE when they name the same cell (column, row) AND the frames saved with the questions show the same board (same_board_frames: an unchanged board
    with other pixels is the same, a new board is not, whatever the run folder, the time or the pixels of the cell). Nothing else makes two answers the
    same rune. UNREADABLE is the result when a frame cannot be read or compared: True on the side that refuses (the judge stays out), False on the side
    that settles records (nothing is settled on a guess)."""
    try:
        a, b = q.item(review, key), q.item(review, other)
        if a.get('kind') != 'cells' or b.get('kind') != 'cells' or (a.get('col'), a.get('row')) != (b.get('col'), b.get('row')) or a.get('col') is None:
            return False
        if a.get('frame') and a.get('frame') == b.get('frame'):
            return True   # the very same frame
        for meta in (a, b):   # the file must still be the frame of its question (a capture written over the same name is not)
            if not meta.get('frame') or _digest(meta['files']['pre']) != meta['frame']:
                raise ValueError('the frame of the question changed or is missing')
        return same_board_frames(a['files']['pre'], b['files']['pre'], (a['col'], a['row']))
    except (OSError, ValueError, KeyError, TypeError, AttributeError, ImportError):
        return unreadable


def _hash(review, key):
    try:
        return q.item(review, key).get('crop_hash') or None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def same_input(review, key, other):
    """True when the crops of the two items have the same pixels. This is NOT an identity of the rune (equal pixels on another board are another rune, so
    nothing is settled by it). It is the rule of the cache (review 76 round 2 M1, restored in work order 79 round 5, refusing side only): the judge cache is
    keyed by the crop pixels, so an input that the user has decided about (answered with a rune answer, or rejected as wrong) must not be answered by the
    judge again, on any board."""
    mine = _hash(review, key)
    return bool(mine and mine == _hash(review, other))


def pixel_block(review, key, record=None):
    """Why the item KEY takes no provisional answer, or '' (the ask side of the one identity rule; no model call is made when it says why):
      - the user answered, in any way (a rune answer of any state or handling, on hold, free text), an item that is THE SAME RUNE (same_rune): the user decides;
      - the user gave a rune answer for an item with the same crop pixels (same_input, any board): the cache rule;
      - RECORD (when given) repeats the type and states of an answer that the user called WRONG for the same rune, or for the same crop pixels (same_input,
        any board: the judge cache would hand the rejected answer back): a rejected answer does not come back.
    A frame that cannot be compared refuses.
    Work order 145: the same three rules refuse a RECORD of the app (the stricter side: the answer on the PC decides; the text then says that the answer of the
    app is not taken). And for the judge (RECORD is None or a judge record): the item holds an open record of the app: the user answered it there, so the judge
    is not asked (no model call)."""
    try:
        q.item(review, key)
    except (OSError, ValueError, KeyError):
        return ''
    stays_out = 'the answer of the app is not taken' if is_app(record) else 'the judge is not asked'
    if not is_app(record):
        mine = load(review).get(key)
        if mine is not None and is_app(mine) and mine['status'] == 'provisional':
            return 'the user answered this item in the phone app (not confirmed on the PC yet): the judge is not asked'
    rows = q.sheet(review)
    for other, row in rows.items():
        if other != key and user_answered(row) and same_rune(review, key, other, unreadable=True):
            return f'the user answered the same rune on another capture of this board (item {other[:12]}): the user decides, {stays_out}'
        if other != key and row.get('label') and not row.get('answer') and same_input(review, key, other):
            return f'the user answered the same pixels (item {other[:12]}): the answer covers them, {stays_out}'
    if record is not None:
        for other, old in load(review).items():
            if other != key and old['status'] == 'wrong' and (old['base'], old['states']) == (record['base'], record['states']) and (same_rune(review, key, other, unreadable=True) or same_input(review, key, other)):
                return f'the user called this answer ({label_of(old)}) wrong for the same rune or the same pixels (item {other[:12]}); a rejected answer does not come back'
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
    """What the confirm views show: the record, its crop file, the frame, the cell and the number of uses so far, and `source` ('judge' or 'app').
    Work order 145: for a record of the app, `origin` says where it came from. The confirm view of the pi pane (.pi/extensions/ask-user, not changed by that
    order) prints `model`, `confidence`, `reason` and `enemy_skill` of every item under judge words: for a record of the app these three texts name the app
    and say that no judge was asked (the record itself has no such field, and no confidence is given)."""
    meta = q.item(review, record['key'])
    used = uses(review, record['key'])
    if is_app(record):   # the use log is kept by item: the uses of a record that this answer of the app replaced (a judge record, an older answer) are not its uses
        used = [use for use in used if use.get('source') == APP and (use.get('answer'), use.get('handling')) == (label_of(record), record['handling'])]
    out = dict(record, crop=str(Path(review) / 'items' / record['key'] / 'crop.png'), frame=meta['files'].get('pre', ''),
               col=meta.get('col'), row=meta.get('row'), label=label_of(record), uses=len(used),
               enemy_skill=record.get('enemy_skill', ''), stamp=record['time'], source=APP if is_app(record) else 'judge')
    if is_app(record):
        out.update(origin=origin_text(record), model='The phone app (YOUR answer in the app, not a judge model)',
                   reason=f'This is not a judge answer: you gave it in the phone app ({origin_text(record)}). It has no confidence.',
                   enemy_skill='nothing: no judge was asked, the answer is from the phone app')
    return out


CHANNELS = ('pane', 'page', 'terminal')   # the places where the user themselves confirms (the pi pane, the review page, a terminal)


def confirm_form(record, channel='', remark=''):
    """The pane_answer payload (key, base, states, handling, remarks) that stores this answer as the USER's answer. The caller runs
    pane_answer.save, the normal path: human_label, then learn.py. Only the user's 'correct' reaches here; the channel is written into the remark.
    Work order 145: the remark of a record of the app names the app, the session folder, the frame and the cell."""
    if is_app(record):
        source = f'answer of the user in the phone app ({origin_text(record)})'
    else:
        source = f'judge answer of {record["model"]} (confidence {record["confidence"]:.2f})'
    return dict(key=record['key'], base=record['base'], states=list(record['states']), handling=record['handling'],
                remarks=remark or f'confirmed by the user in the {channel or "unknown channel"}: {source}')


def check_stamp(record, stamp):
    """The verdict must be about the judge answer (or the answer of the app) that the user saw: STAMP is the time of that record. Raises StoreError otherwise."""
    if not stamp or stamp != record['time']:
        if is_app(record):
            raise StoreError('The answer of the app changed (or the verdict has no stamp): look at the answer again before you confirm it.')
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
    """Log and print ONE line for a use of a provisional answer in a pre-touch check. Returns the printed line. Work order 145: the line and the log entry
    of a record of the app name the app and where the answer came from (source 'app'; no model, no confidence)."""
    where = where or context()
    if is_app(record):
        line = (f'PROVISIONAL app answer used ({klass}): item {record["key"][:12]} {label_of(record)} / {record["handling"]} given by the user in the phone app '
                f'({origin_text(record)}), NOT confirmed by the user on the PC; {what}')
        print(line, file=sys.stderr, flush=True)
        _append(review, USE_LOG, dict(time=timestamp(), key=record['key'], source=APP, session=record['session'], session_frame=record['session_frame'],
                                      cell=record['cell'], device_class=klass, what=what, run=where['run'], turn=where['turn'], answer=label_of(record),
                                      handling=record['handling']))
        return line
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


def _flag_line(key, use, record, user, note):
    """One line of the flagged list: the use USE of the record RECORD (item KEY) that is wrong now. A judge record keeps the fields of work order 76; a record
    of the app (work order 145) has source 'app', its answer and where it came from, and no judge field. The use log is kept by item: a use line WITHOUT the
    source app under a record of the app is a use of the judge record that the app answer replaced (the same answer, else put() flagged it at the replacement):
    its line has the judge fields as the use line holds them, and `replaced_by` app."""
    line = dict(flagged=timestamp(), key=key, run=use.get('run'), turn=use.get('turn'), used_at=use.get('time'), device_class=use.get('device_class'))
    if is_app(record) and use.get('source') == APP:
        line.update(source=APP, answer=label_of(record), handling=record['handling'], session=record['session'], session_frame=record['session_frame'],
                    cell=record['cell'])
    elif is_app(record):
        line.update(judge_answer=use.get('answer'), judge_handling=use.get('handling'), judge_model=use.get('model'), judge_confidence=use.get('confidence'),
                    replaced_by=APP)
    else:
        line.update(judge_answer=label_of(record), judge_handling=record['handling'], judge_model=record['model'], judge_confidence=record['confidence'])
    line['user_answer'] = user or None
    if note:
        line['note'] = note
    return line


REPLACED_NOTE = 'replaced by another answer of the user in the phone app (not confirmed on the PC yet)'


def _flag_replaced(review, old, record):
    """put(): the record RECORD of the app replaced the provisional record OLD of the same item (a judge record, or an older record of the app), with ANOTHER
    answer. Every use of the item that is not flagged yet goes to the flagged list (the fields of OLD, the note REPLACED_NOTE, the new answer of the app as
    `app_answer`; `user_answer` stays empty: the answer of the app is not confirmed). Returns the number of flagged uses."""
    done = {(f.get('key'), f.get('used_at')) for f in flagged(review)}
    hits = 0
    for use in uses(review, old['key']):
        if (old['key'], use.get('time')) in done:
            continue
        _append(review, FLAGGED, dict(_flag_line(old['key'], use, old, None, REPLACED_NOTE), app_answer=label_of(record), app_handling=record['handling']))
        hits += 1
    if hits:
        print(f'{hits} move(s) used the {kind_text(old)} {old["key"][:12]} ({label_of(old)}) that the user replaced in the phone app with {label_of(record)}: '
              f'listed in {paths(review)[2]}', file=sys.stderr)
    return hits


def mark_wrong(review, key, user=None, note=''):
    """The user says the judge was wrong: the answer stops counting at once, and every move that used it is written to the flagged
    list (run folder, turn) for the commander. USER: the user's answer (a dict) when known. Returns the list of flagged uses.
    Work order 145: the same for a record of the app. NOTE (withdraw_app: 'by the user in the app') is stored in the record and in each flagged line."""
    record = set_status(review, key, 'wrong', **(dict(note=note) if note else {}))
    if record is None:
        return []
    hits = []
    done = {(f.get('key'), f.get('used_at')) for f in flagged(review)}
    # Work order 79 round 2 (review 79 M2): "wrong" is about the rune, not about one capture. A sibling record (another item with the same crop pixels
    # and the same type and states, asked on another capture of the unchanged board) is the same answer: it stops too, and its uses are flagged.
    for other in [key] + siblings(review, key, record):
        shown = record
        if other != key:
            old = set_status(review, other, 'wrong', **(dict(note=f'the same answer for the same rune (item {key[:12]}) was called wrong {note}') if note else {}))
            if old is None:
                continue
            if is_app(old) or is_app(record):
                shown = old   # the two records are of different sources: the line of a sibling names its own source (two judge records: as before)
        for use in uses(review, other):
            if (other, use.get('time')) in done:
                continue   # a use is flagged once
            done.add((other, use.get('time')))
            hits.append(use)
            _append(review, FLAGGED, _flag_line(other, use, shown, user, note))
    if hits:
        print(f'{len(hits)} move(s) used the wrong provisional answer {key[:12]}: listed in {paths(review)[2]}', file=sys.stderr)
    return hits


def withdraw_app(review, key, session):
    """The user takes an answer back IN THE APP (work order 145; design 4.4: Fix, Clear, Send): the open record of the app for the item KEY gets the status
    `wrong` with the note 'by the user in the app'. It stops counting at once and every use of it is flagged, as for each `wrong`. SESSION: the session folder
    of the service that asks; only an answer of THAT session can be taken back there. Returns the list of flagged uses ([] also for a record that this call
    already withdrew). Raises StoreError when the item has no record of the app, when it is of another session, or when the user settled it on the PC
    (confirmed: it is the user's answer now; wrong: nothing is left to take back). A call for the item of a JUDGE record is refused. A judge record with
    the same type and states for the same rune on another capture stops too (the sibling pass of mark_wrong: `wrong` is about the rune), and this is
    final (review 145 N6). Like every `wrong` it is final: the item takes no new provisional answer afterwards (put), from the app or from the judge.
    Review 145 M1: a withdraw lifts the stop that this answer put on a judge answer for the same rune (app_against). The judge answer then counts as it
    did before the user answered in the app, unless it names the type and states that were taken back (the `wrong` cover of usable)."""
    record = load(review).get(key)
    if record is None or not is_app(record):
        raise StoreError('there is no answer of the app for this item')
    if record['session'] != session:
        raise StoreError('the answer of the app for this item is of another session: it can be taken back only there, or on the PC')
    if withdrawn_in_app(record):   # by this call before, or by the withdraw of the same answer for the same rune on another capture (review 145 L6: not "on the PC")
        return []
    if record['status'] != 'provisional':
        raise StoreError(f'the user already settled the answer of the app for this item on the PC ({record["status"]})')
    return mark_wrong(review, key, note=APP_NOTE)


def siblings(review, key, record=None):
    """Keys of the OTHER provisional records (status provisional) for THE SAME RUNE (same_rune) with the same type and states."""
    record = record or load(review).get(key)
    if record is None:
        return []
    return [other for other, old in load(review).items()
            if other != key and old['status'] == 'provisional' and (old['base'], old['states']) == (record['base'], record['states']) and same_rune(review, key, other)]


def reconcile(review, key, row):
    """Called by review_queue.human_label after the USER saved a rune answer ROW for item KEY: a judge answer for it is settled.
    The same answer: confirmed. Another one: wrong (the moves that used it are flagged). Returns the new status or None.
    The records for THE SAME RUNE on another capture (same_rune) are settled by the same answer; a record for another rune is never touched. The own
    record is settled FIRST, so that no use is flagged twice."""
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
APP_STOPS = 'the user said something else about this rune in the phone app'   # the start of the reason of decide() for a judge record that app_against stops


def app_against(review, key, record, everything=None):
    """Review 145 round 2, M1: (item key, record) of a record of the APP that stops the JUDGE record RECORD of the item KEY, or None.
    It stops when ALL hold: it is a record of the app; the user did not withdraw it in the app (withdrawn_in_app; every other status stops: provisional,
    confirmed, and `wrong` by a verdict on the PC, which says that the answer of the app was wrong and not that the judge is right); it names another type,
    other states or another handling than RECORD (answer_of); and it is about THE SAME RUNE (same_rune; a frame that cannot be compared stops, as in every
    refusing rule) or about an item with the same crop pixels (same_input: the store-wide cover reads pixels, so a judge answer for equal pixels would
    cover the cell that the user named otherwise).
    The policy entry of the app is NOT read: open or closed, the word of the user in the app stops a judge answer that says something else. A record of
    the app never stops a record of the app, and RECORD itself as a record of the app is never stopped here. EVERYTHING: load(review), when the caller has it."""
    if is_app(record):
        return None
    mine = answer_of(record)
    for other, old in (load(review) if everything is None else everything).items():
        if other == key or not is_app(old) or withdrawn_in_app(old) or answer_of(old) == mine:
            continue
        if same_rune(review, key, other, unreadable=True) or same_input(review, key, other):
            return other, old
    return None


LIFT = 'to lift it, confirm the judge answer on the PC or answer the question'   # review 145 N4: the line of a stopped judge answer says the way out
WITNESS_STOPS = 'an answer that was stopped still speaks against this one'       # the start of the reason of a record that stopped() takes out as part of a group
NO_DEVICE = 'no device is known'                                                 # the start of the reason of a record of the app while the device class is a fallback


def base_decide(review, record, policy, klass):
    """(True, '') when the provisional RECORD, LOOKED AT ALONE, may count like a user answer on a device of class KLASS: judge_policy.decide (device class,
    model, threshold, states; for a record of the app its source entry, judge_policy.decide_source) and, when the class says `reader_colour` (the real
    phone), the colour that the judge names must be the colour that the reader sees in the crop of the item (cell_colour.py). A cell without a readable
    colour, or another colour, does not count: the form stays with the user. A record of the app has NO colour test here: its one reader, rule b, compares
    the colour of the answer with the colour that the reader of the board gave (turn.ordinary). One case has no such comparison and is the design as approved
    (DESIGN-EDITOR 4.2, point 4): a cell that the reader flags as a glow (`X^`) with the answer `enhanced` (turn.enhanced_marks).
    This is decide() as it was before review 145 (head e2561de). It does not look at any other record: decide() and usable() do."""
    import judge_policy
    ok, why = judge_policy.decide(record, policy, klass)
    if not ok:
        return ok, why
    if not is_app(record) and policy['classes'][klass].get('reader_colour'):
        import cell_colour
        import cv2
        crop = cv2.imread(str(Path(review) / 'items' / record['key'] / 'crop.png'))
        seen = cell_colour.colour_of(crop)
        if seen is None:
            return False, 'the reader sees no clear colour in this cell, so the judge colour cannot be checked'
        if seen != record['base']:
            return False, f'the judge says {record["base"]} but the reader sees {seen} in this cell'
    return True, ''


def _app_reason(record, other, old):
    """The reason of decide() for the JUDGE record RECORD that the record OLD of the app (item OTHER) stops (app_against)."""
    state = dict(provisional='not confirmed on the PC yet', confirmed='confirmed on the PC', wrong='called wrong on the PC').get(old['status'], old['status'])
    against = ('does not count: a `wrong` for the answer of the app does not make the judge right' if old['status'] == 'wrong'
               else 'does not count against the word of the user')
    return (f'{APP_STOPS} (item {other[:12]}: {label_of(old)} / {old["handling"]}, {origin_text(old)}; {state}): the judge answer '
            f'{label_of(record)} / {record["handling"]} {against}, the cell is asked again; {LIFT}')


def listed(review, policy, klass, everything=None):
    """[(record, row, item)]: THE LIST AS IT WAS BEFORE REVIEW 145 (head e2561de), and so the list of the WITNESSES: each provisional record that may count
    when it is looked at alone (base_decide), for a plain rune question that the user has not answered, and that no `wrong` verdict covers. ROW is shaped
    like a labels.csv row (so the pre-touch readers can validate it like one) and carries _provisional = the record, who judge:<model>, source 'judge'.
    Work order 145: a record of the app that its source entry lets count is in the list too: who and source 'app', `_scope` 'board' (a judge row: 'store').
    The RECORD of such an entry is a view of the stored record with two more keys, `model` (a text that names the app) and `confidence` (not-a-number),
    because board_answers.match formats both. ITEM is the item of the record (review_queue.item).
    usable() gives this list without the records of stopped(). EVERYTHING: load(review), when the caller has it."""
    out = []
    rows = index = None
    everything = load(review) if everything is None else everything
    wrong = [(k, r) for k, r in everything.items() if r['status'] == 'wrong']
    for key, record in everything.items():
        if record['status'] != 'provisional':
            continue
        # a `wrong` verdict covers every judge answer for THE SAME RUNE with the same type and states (belt and braces for a record written without the sibling pass)
        if any((r['base'], r['states']) == (record['base'], record['states']) and (same_rune(review, k, key, unreadable=True) or same_input(review, k, key)) for k, r in wrong):
            continue
        if not base_decide(review, record, policy, klass)[0]:
            continue
        if rows is None:   # read the sheet and the questions once, and only when a record passes the policy
            rows, index = q.sheet(review), q.QuestionIndex(review)
        app = is_app(record)
        shown = dict(record, model=APP_SHOWN, confidence=float('nan')) if app else record
        try:
            meta = q.item(review, key)
            if meta['kind'] != 'cells' or index.prompt(key, meta) or user_row(review, key, rows) is not None:
                continue
            if app and record['cell'] != f'{meta.get("col")},{meta.get("row")}':
                continue   # put() refuses such a record; a line written by hand counts nothing
            row = dict(id=key, label=label_of(record), source=APP if app else 'judge', who=record['who'], time=record['time'], base=record['base'],
                       state=';'.join(record['states']), handling=record['handling'], answer='', remarks='', extra='',
                       evidence=meta['files']['pre'], _provisional=shown, _scope='board' if app else 'store')
        except (OSError, ValueError, KeyError, TypeError):
            continue
        out.append((shown, row, meta))
    return out


def _meets(a, b):
    """How a reader can put the two LISTED answers A and B (dicts of stopped(): answer, states, handling, cell, frame, pixels) against each other, as a
    text, or '' when no reader can. WIDER than each reader, never narrower (a pair that is named here and never meets in a reader costs an answer; a pair
    that meets in a reader and is not named here would let a stop open a cell):
      - the same cell position (column, row) with another answer. Rule b (board_answers.recent) takes the answers of one cell together and gives none when
        they name two colours or states. Which captures it takes together is decided by the board test of its CALLER (and by no board test at all in its
        10-minute window), so the store cannot name the board here: every board counts;
      - the same crop pixels with another answer (KnownStates: one pixel hash with two types or state sets is no answer, the older one stays);
      - the same states with another handling (KnownStates: one type and state set with two handlings, and the kind of ONE state over all types);
      - the same capture and cell (two items of one frame: the readers keep one answer for such a sample, and an answer with broken evidence blocks it)."""
    if a['answer'] != b['answer']:
        if a['cell'] == b['cell']:
            return 'the same cell position'
        if a['pixels'] and a['pixels'] == b['pixels']:
            return 'the same pixels'
        if a['states'] == b['states'] and a['handling'] != b['handling']:
            return 'the same states with another handling'
    elif a['cell'] == b['cell'] and a['frame'] and a['frame'] == b['frame']:
        return 'the same capture and cell'
    return ''


def stopped(review, policy, klass, everything=None, app_known=True, entries=None):
    """{item key: reason}: the LISTED records (listed()) that are NO ANSWER on a device of class KLASS. Review 145 round 3 (N1): a stop never removes a witness.
    First the records that a rule of review 145 stops:
      - a judge record while a record of the app says something else about the same rune (app_against; the reason starts with APP_STOPS);
      - a record of the app when APP_KNOWN is false: the device class is the fallback for "no device known" (judge_policy.class_known, review 145 L3; the
        reason starts with NO_DEVICE).
    Before review 145 such a record was in the list, so it also spoke AGAINST the other records in the readers. It must not stop doing that because it was
    stopped: then EVERY listed record that a record of this result can meet in a reader (_meets) is in the result too (the reason starts with
    WITNESS_STOPS), and every record that THAT record can meet, until no more is found. The whole group goes, not only the first neighbours: a record that
    leaves the list must not let a third record count that it kept out before.
    With no record of the app in the store the result is empty. ENTRIES: listed(...), when the caller has it."""
    everything = load(review) if everything is None else everything
    if not any(is_app(record) for record in everything.values()):
        return {}   # each stop of review 145 starts at a record of the app
    entries = listed(review, policy, klass, everything) if entries is None else entries
    facts, out = {}, {}
    for shown, row, meta in entries:
        key, record = row['id'], everything[row['id']]
        facts[key] = dict(record=record, answer=(record['base'], tuple(record['states']), record['handling']), handling=record['handling'],
                          states=tuple(sorted(q.canonical_states(record['states']))), cell=(meta.get('col'), meta.get('row')), frame=meta.get('frame'),
                          pixels=meta.get('crop_hash'))
        if is_app(record):
            if not app_known:
                out[key] = (f'{NO_DEVICE} (no serial, or two serials that differ), and an answer of the app counts only on a named phone: the app answer '
                            f'{label_of(record)} / {record["handling"]} is no answer here')
            continue
        against = app_against(review, key, record, everything)
        if against:
            out[key] = _app_reason(record, *against)
    todo = list(out)
    while todo:
        witness = todo.pop()
        for key, mine in facts.items():
            how = '' if key in out else _meets(facts[witness], mine)
            if how:
                said = facts[witness]['record']
                out[key] = (f'{WITNESS_STOPS} (item {witness[:12]}: {label_of(said)} / {said["handling"]}; {how}): the {kind_text(mine["record"])} '
                            f'{label_of(mine["record"])} / {mine["handling"]} does not count while that answer waits for the user, the cell is asked again; '
                            f'to lift it, settle the answers that wait on the PC (pane_answer.py pending) or answer the question')
                todo.append(key)
    return out


def decide(review, record, policy, klass, everything=None, app_known=True):
    """(True, '') when the provisional RECORD may count like a user answer on a device of class KLASS: base_decide (the record alone: policy, reader colour)
    and no stop.
    Review 145 round 2, M1: a JUDGE record does not count while a record of the app says something else about the same rune (app_against; the reason starts
    with APP_STOPS). On every device class, and whatever the policy entry of the app says.
    Review 145 round 3, N1: a record does not count either while it is in stopped(): a stopped record can meet it in a reader (the reason starts with
    WITNESS_STOPS). APP_KNOWN: false when the device class is the fallback for "no device known" (judge_store.current knows; a caller that names KLASS
    itself says true).
    It is decided HERE, so that usable (rule b, KnownStates) and the verdict of the ask flow (judge.verdict) say the same: the form is not taken away for
    an answer that the gate refuses. EVERYTHING: load(review), when the caller has it.
    Work order 148 round 2 (review 148, M3): THE MARK GUARD is asked here too (mark_guard.counts), last: a provisional `normal` or `enhanced` whose picture
    is not a clean rune that the user confirmed (or whose cell the reader flags), and an answer for a rune that has another listed provisional record which
    the guard refuses, does NOT count, and the reason starts with `mark guard:`. So the ask flow keeps the form (mode `first`: it is shown; mode `after:N`:
    it comes back) instead of saying "it counts" for an answer that the gate refuses. This one rule is in decide() and NOT in usable(): the two readers ask
    the guard themselves, and they need the refused record in their list as a witness (a stop never removes a witness; review 148, M2).
    Work order 155 (issue #135): at rule b the guard asks the edge form that rule a asks for the board of the answer. So that this verdict says what rule b says,
    mark_guard.counts reads the board state from the frame of the question (mark_guard.board_form: the count of cells that are not pixel-identical with the
    gallery of rule a; pixels only, never looser than rule a on that frame). The store-wide cover still asks both edge forms; it is asked for a cell that the
    reader flags, which the guard refuses in any case. Round 2 (review 155, H1): rule b also holds the LIVE cell against the clean runes of the user, so counts asks the
    same of the cell of the question, in the size of the live board (mark_guard.asked). What this verdict cannot know is the live board."""
    ok, why = base_decide(review, record, policy, klass)
    if not ok:
        return ok, why
    against = app_against(review, record['key'], record, everything)
    if against:   # also for a record that is not in the list (a free-text question, an item that the user answered)
        return False, _app_reason(record, *against)
    why = stopped(review, policy, klass, everything, app_known).get(record['key'])
    if why:
        return False, why
    try:
        import mark_guard
        return mark_guard.counts(review, record, [(row['id'], shown) for shown, row, _ in listed(review, policy, klass, everything)])
    except Exception as error:   # the guard cannot run: the answer does not count
        return False, f'mark guard: it cannot run ({type(error).__name__}: {str(error)[:120]})'


def usable(review, policy, klass, app_known=True):
    """[(record, row)]: provisional answers that the POLICY lets count like a user answer on a device of class KLASS: listed() (each record alone: the
    policy, the reader colour, no user answer, no `wrong` verdict) without stopped().
    Review 145 M1: a judge record that a record of the app stops (app_against) is left out with one line, also when the record of the app itself counts
    nothing (a closed entry, another device class, a state outside the entry).
    Review 145 round 3, N1: so is each listed record that a stopped record can meet in a reader (stopped(): a stop never removes a witness), with one line.
    APP_KNOWN false (judge_store.current, when no device is known): a record of the app is no answer, and is a witness in the same way."""
    everything = load(review)
    entries = listed(review, policy, klass, everything)
    out_of = stopped(review, policy, klass, everything, app_known, entries) if entries else {}
    out = []
    for shown, row, _ in entries:
        why = out_of.get(row['id'])
        if why:   # one line, as for an answer of the user on the PC (provisional_entries)
            print(f'PROVISIONAL {kind_text(shown)} {row["id"][:12]} ({label_of(shown)}) dropped: {why}', file=sys.stderr)
            continue
        out.append((shown, row))
    return out


def board_scoped(record, row):
    """True when the pair (record, row) of usable() counts only for the cell and the board of its answer: a record of the app (work order 145). Each sign of the
    app decides alone (the record, the row, the view inside the row), so that a pair that lost one mark is still kept away from the store-wide reader."""
    return bool(is_app(record) or row.get('_scope') == 'board' or row.get('who') == APP or row.get('source') == APP or is_app(row.get('_provisional')))


def provisional_entries(review, entries, provisional, portable=None):
    """[(key, row)] of the PROVISIONAL (record, row) pairs (usable()) to read next to ENTRIES, the (key, row) pairs of the review sheet.
    Work order 145, THE SCOPE of a record of the app (the approval in judge-policy.json: only the cell and the board of the answer). This function has two
    callers. board_answers.recent (rule b of the turn) calls it WITHOUT `portable`: it is the reader of ONE board, and it takes an answer only for its cell,
    with the pixel test of its saved crop, on the unchanged board. known_states.user_answers (KnownStates) calls it WITH `portable`: it is the store-wide
    reader, where an answer covers equal pixels on every later board and names the kind and the handling of a state. A board-scoped pair (board_scoped) is
    returned ONLY when `portable` is not given. The test `Scope` of test_judge_145_app.py reads both call lines in the two files and fails when another
    caller appears; a new reader must be reviewed for the scope before it gets such a pair.
    Only for a cell that has no user answer in ENTRIES and none in PORTABLE (the portable labelled rows, by sample key): a user answer
    always wins, and a user answer that is invalid or held blocks the cell for the judge answer too (the callers block that sample).
    Work order 79 round 4: ONE identity rule (same_rune). A provisional answer is left out, with one line, when the user answered, in ANY way (any state,
    any handling, held or not, free text), an item that is THE SAME RUNE (the same cell and the same board), in any order of time. An answer for another
    rune, another board or another run is never touched; a card item never counts."""
    import labelled
    store_wide = portable is not None
    have = set(portable or ())
    labelled_keys = set()   # the user's rune answers (not free text): their crop pixels are covered everywhere (same_input)
    answered = []   # the keys of the user's rows for rune items (any state, any handling, held or not, free text)
    for key, row in entries:
        if not user_answered(row):
            continue
        try:
            meta = q.item(review, key)
            if meta.get('kind') != 'cells':   # a card name given at a grid position says nothing about a rune cell
                continue
            answered.append(key)
            if row.get('source') == 'user' and row.get('label') and not row.get('answer'):
                have.add(labelled.sample_key(meta))
                labelled_keys.add(key)
        except (OSError, ValueError, KeyError, TypeError):
            continue
    out = []
    for record, row in provisional:
        if store_wide and board_scoped(record, row):
            continue   # work order 145: never a kind, a handling or the pixels of another board from an answer of the app
        try:
            sample = labelled.sample_key(q.item(review, row['id']))
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if sample in have:
            continue
        mine = next((k for k in answered if k != row['id'] and (same_rune(review, row['id'], k, unreadable=True)
                                                              or (k in labelled_keys and same_input(review, row['id'], k)))), None)
        if mine:
            print(f'PROVISIONAL {kind_text(record)} {row["id"][:12]} ({label_of(record)}) dropped: the user answered the same rune on another capture of '
                  f'this board (item {mine[:12]}); the answer of the user decides', file=sys.stderr)
            continue
        out.append((row['id'], row))
    return out


def current(review, env=None, path=None, serial=None):
    """usable() for this process: the device class (SERIAL: the device that gets the input, see judge_policy.device_class), the policy file.
    A broken policy counts nothing.
    Review 145 L3: an answer of the app (a board-scoped pair) is given only when the device class comes from ONE NAMED device (judge_policy.class_known).
    With no serial at all, or with two different serials, the class `phone` is only the strict fallback of the judge; the app counts on the phone ONLY, so
    there it would be the open side.
    Review 145 round 3: such a record of the app is no answer, but it stays a WITNESS (stopped(): before review 145 it was in the list and spoke against a
    judge answer for its cell at rule b). So usable() gets APP_KNOWN false and leaves out the records that it can meet in a reader. With a closed entry,
    and on a named device, the judge pairs are as before."""
    import judge_policy
    if not paths(review)[0].is_file():
        return [], judge_policy.device_class(env, serial)
    policy, klass, error = judge_policy.effective(None, path, env, serial)
    if policy is None:
        print(f'warning: provisional judge answers are not used: {error}', file=sys.stderr)
        return [], klass
    known = judge_policy.class_known(env, serial)
    pairs = usable(review, policy, klass, app_known=known)
    if not known:   # usable() left them out already (stopped()); this line stays as the second lock
        pairs = [(record, row) for record, row in pairs if not board_scoped(record, row)]
    return pairs, klass
