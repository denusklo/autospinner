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

Work order 76: a PROVISIONAL judge answer (judge_store.py) counts like a user answer here only when judge-policy.json lets it count on
this device class (on a real phone only a plain normal rune whose colour the reader confirms), only for a cell without any user answer, and never teaches. The answer dict then carries
`provisional` (the record); match() prints one line and logs the use (run folder, turn) and says so in its note.

Work order 148 (issue #125): a provisional answer is judged by the mark guard before it counts here (phone/tools/mark_guard.py: the picture of the cell saved with the
question must look like a clean rune of that colour and state that the USER confirmed; the marks with a pixel mask of rule a are taken out). A refused record is not in
the list of recent(); the list carries `guard` = {(col, row): reason} so that turn.ordinary can name the guard in its stop. A user answer is never judged.

Work order 155 (issue #135): the guard asks the edge form that rule a asks for THE BOARD of the answer. turn.ordinary gives the state of its board (`edge`: 'none' for a
board that differs as a whole, 'shimmer', 'strict') to recent() and to match(); the list of recent() carries the state that its provisional answers were judged for
(`edge`). No state given, or the 10-minute window (no board): both edge forms, as before. match() refuses a provisional answer that was judged for a looser board state
than the one it is asked for. Round 2 (review 155, H1): the LIVE cell itself must look like a clean rune of the user too. The answer dict carries the clean runes that recent()
read (`clean`), and match() gives them and the mask of rule a to mark_guard.live.
Round 3 (review 155 round 2, M2): a saved answer opens only a rune that looks like the one that was answered. An answer of the USER is not judged, but it stands for the picture
that he saw: the live cell must show the cell of the frame of the question (`question` of the answer dict) inside the strong limits, the bottom band, the faint limit and the
strict edge line (mark_guard.same_picture: the same comparison as for a provisional answer). The pixel test of rule b (the strong limits) hid a thin frame that came after his
answer. A refusal goes to `changed` = {(col, row): reason} of the list, so that turn.ordinary can name it in its stop; the cell is then asked again.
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


class Answers(list):
    """The list of recent(), with `guard` = {(col, row): why the mark guard refused the provisional answer for that cell of this board} (work order 148), and `edge` =
    the board state that the mark guard judged the provisional answers of this list for (work order 155: 'none', 'shimmer', or None = both edge forms), and `changed` =
    {(col, row): why match() did not use the answer of the USER for that cell: the live cell is not the picture that he answered} (work order 155 round 3)."""

    def __init__(self, rows=(), guard=None, edge=None):
        super().__init__(rows)
        self.guard = dict(guard or {})
        self.edge = edge
        self.changed = {}


LOOSE = {'none': 2, 'shimmer': 1}   # work order 155: how many edge tests of rule a a board state takes away from the mark guard (every other state: 0, both forms are asked)


def edge_of(edge, board=True):
    """The board state EDGE as the mark guard reads it: 'none' or 'shimmer' when a board is given and turn.ordinary said so; else None (both edge forms)."""
    return edge if board and isinstance(edge, str) and edge in LOOSE else None


def review_dir(review=None):
    import known_states
    return Path(review or os.environ.get('TOS_REVIEW') or known_states.REVIEW)


_PRE_HASHES = {}   # (path, mtime_ns, size) -> sha of each of the 30 cells of the frame saved with a question


def pre_cell_hash(path, index):
    """Hash of cell INDEX of the frame saved with a question. Work order 60 round 3: recent() checked every answered item by reading its
    whole frame again at every call (about 100 PNGs, 5 s per call in the main folder, 15 calls in one test file). The 30 hashes of a
    frame are now computed once per process; the key holds the file's modification time and size, so a changed frame (found live:
    arena-t1/f2.png) is read again and the check stays exact. Raises OSError or ValueError as before."""
    from rune_data import cells, frame
    import labelled
    stat = Path(path).stat()
    key = (str(path), stat.st_mtime_ns, stat.st_size)
    if key not in _PRE_HASHES:
        _PRE_HASHES[key] = [labelled.sha(cell.tobytes()) for cell in cells(frame(Path(path), True))]
    return _PRE_HASHES[key][index]


def recent(review=None, now=None, minutes=WINDOW_MINUTES, board=None, similar=None, skip=(), edge=None):
    """[dict(col, row, colour, state, time, crop)] of validated, current, unambiguous answers for ordinary runes.

    The rules of known_states.user_answers (page answer, evidence, crop pixels, no blocked question), but a row that is
    invalid is skipped alone: an old answer whose frame file changed (found live: arena-t1/f2.png) must not hide the
    answer of this board. Raises OSError or ValueError only if the sheet itself cannot be read.

    BOARD (the 30 cells of the live board) with SIMILAR(cell, saved_cell, bottom): work order 57. The 10-minute window
    is then dropped; an answer counts, however long the user took, while all 30 cells of the board still pass SIMILAR
    against the frame saved with the question (the board is unchanged since the question). Else the window applies.

    SKIP (work order 62, review 57): cells (x, y) that a known mark explains (GO, END, skull, lock glow ...). They animate and are
    not compared, so a board with a moving mark does not lose every answer. The unchanged-board test stops at the first cell
    that fails, and tries the answered cell first (it is the cheap and the likely one to fail).

    EDGE (work order 155): the state of BOARD as turn.ordinary found it ('none': the board differs from the gallery of rule a as a whole; 'shimmer'; 'strict'). The mark
    guard then asks a provisional answer the edge form that rule a asks on this board. Without BOARD (the 10-minute window) EDGE is not read: both edge forms."""
    edge = edge_of(edge, board is not None)
    import known_states
    import labelled
    import review_queue
    from review_queue import ORDINARY, BASES, HANDLING, rune_label, state_names
    review = review_dir(review)
    now = now or datetime.now(timezone.utc)
    questions = review_queue.QuestionIndex(review)
    rows, blocked = [], set()   # BLOCKED: samples with a free-text question or an answer on hold (learn-hold.json): no rule for them
    entries = list(review_queue.sheet(review).items())
    klass = ''
    try:
        import judge_store
        provisional, klass = judge_store.current(review)
        if provisional:
            entries += judge_store.provisional_entries(review, entries, provisional)
    except (OSError, ValueError, KeyError, TypeError) as error:   # a broken provisional store counts nothing
        print(f'warning: provisional judge answers are not used: {error}', file=sys.stderr)
    for key, r in entries:
        prov = r.get('_provisional')
        try:
            meta = review_queue.item(review, key)
            if meta['kind'] != 'cells':
                continue
            sample = labelled.sample_key(meta)
            if not questions.recognition(key, meta):
                if questions.open_question(key, meta, r):
                    continue   # work order 89: an unanswered free-text question blocks nothing
                blocked.add(sample)
                continue
            if r.get('answer') or (not prov and (r.get('source') != 'user' or r.get('who') != 'user')):
                continue
            if not prov and known_states.is_held(r):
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
            if pixels != pre_cell_hash(Path(meta["files"]["pre"]), 6 * meta['row'] + meta['col']):
                continue
            crop = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_COLOR)
            stamp = datetime.fromisoformat(r['time'] or '')
            if crop is None or crop.shape != (180, 180, 3) or stamp.utcoffset() is None:
                continue
            rows.append((sample, stamp, meta, base, tuple(sorted(state_names(state))), handling, pixels, crop, prov))
        except (OSError, ValueError, KeyError, TypeError, cv2.error):
            continue   # this row is unusable; fail closed for its cell only
    history = {}
    for sample, stamp, meta, base, states, handling, pixels, crop, prov in rows:
        history.setdefault(sample, {}).setdefault(stamp, []).append((meta, base, states, handling, pixels, crop, prov))
    found, same = [], {}
    refused, clean = {}, None   # work order 148: the cells whose provisional answer the mark guard refused; the user's clean runes (read once, only when a record is judged)
    for sample, versions in history.items():
        if sample in blocked:
            continue
        stamp = max(versions)
        latest = versions[stamp]
        if len({(b, s, h) for _, b, s, h, _, _, _ in latest}) != 1:
            continue
        meta, base, states, handling, pixels, crop, prov = latest[0]
        if board is None:
            if not timedelta(0) <= now - stamp <= timedelta(minutes=minutes):
                continue
        elif stamp > now or not same_board(board, meta, similar, same, skip):
            continue
        if handling != ORDINARY or base not in COLOURS or len(states) != 1 or states[0] not in OK_STATES:
            continue
        refusal = None
        if prov:
            # Work order 148 (issue #125): the mark guard decides if this provisional answer may count at all. It is asked last (after the window or the unchanged-board
            # test), so only a record for THIS board is judged and named. It does not ask who wrote the record. No answer of the guard is a refusal.
            try:
                import mark_guard
                clean = clean or mark_guard.Clean(review)
                fine, why = mark_guard.verdict(review, prov, clean, **({'edge': edge} if edge else {}))   # no board state: the call of work order 148 (both edge forms)
            except Exception as error:   # the guard itself cannot run: the record does not count
                fine, why = False, f'mark guard: it cannot run ({type(error).__name__}: {str(error)[:120]})'
            if not fine:
                refusal = refused[(meta['col'], meta['row'])] = why
                try:
                    print(mark_guard.line(prov, why, (meta['col'], meta['row'])), file=sys.stderr)
                except Exception:
                    print(f'PROVISIONAL answer for cell {meta["col"]},{meta["row"]} REFUSED: {why}', file=sys.stderr)
        question = None
        if refusal is None:
            try:   # round 2: the cell of the frame of the question in the form of the live board, for the live part of the guard (match). Unreadable: the answer opens nothing
                import mark_guard   # work order 155 round 3: also for an answer of the user (mark_guard.same_picture)
                question = mark_guard.question_cell(meta['files']['pre'], meta['col'], meta['row'])
            except Exception:
                question = None
        # Round 2 (review 148, M2): a refused record is never an ANSWER, but it stays a WITNESS: it is in the group of its cell below, exactly as on master.
        found.append(dict(col=meta['col'], row=meta['row'], colour=COLOURS[base], state=states[0], time=stamp, crop=crop,
                          provisional=prov, review=review, device_class=klass, refused=refusal, question=question, clean=clean if prov else None))
    # Two answers for one cell with another colour or state: no answer.
    cells_ = {}
    for a in found:
        cells_.setdefault((a['col'], a['row']), []).append(a)
    out = Answers(guard=refused, edge=edge)
    for group in cells_.values():
        users = [a for a in group if not a['provisional']]
        if users and len(users) < len(group):
            # Work order 79 (review 76 round 2, M2 b): the user's answer for the cell wins over a provisional judge answer, also when the user answered
            # a newer capture of the unchanged board (another item). The provisional answer is dropped, with one line when it disagrees.
            for a in group:
                if a['provisional'] and not a['refused'] and (a['colour'], a['state']) not in {(u['colour'], u['state']) for u in users}:
                    p = a['provisional']
                    print(f"PROVISIONAL judge answer {p['key'][:12]} ({a['colour']}/{a['state']}) for cell {a['col']},{a['row']} dropped: it disagrees with the "
                          f"user's answer for the same cell; the user's answer is used", file=sys.stderr)
            group = users
        elif any(a['refused'] for a in group):
            # Round 2 (M2), the stricter option: a cell with a provisional record that the mark guard refused takes NO provisional answer, also not one that agrees with
            # the refused record (two captures of one rune, and one of them does not look clean: the user decides). On master the refused record was an answer of the
            # group; here it only speaks against the others. So this cell opens only where master opened it, never more.
            continue
        if len({(a['colour'], a['state']) for a in group}) == 1:
            out += group
    return out


def same_board(board, meta, similar, cache, skip=()):
    """True if each of the 30 cells of BOARD (but the SKIP cells) passes SIMILAR(live, saved, bottom) against the frame saved
    with the question. "Unchanged" means: the colour layout is the same within the strong-pixel limits of the tolerant match,
    not pixel equality (review 57). Stops at the first failing cell; the answered cell is tried first."""
    from rune_data import cells, frame
    path = Path(meta['files']['pre'])
    try:
        if path not in cache:
            cache[path] = ([cv2.resize(c, (90, 90), interpolation=cv2.INTER_AREA) for c in cells(frame(path, True))], {})   # 180 px cells like the crops
        saved, done = cache[path]
        if len(board) != 30 or len(saved) != 30:
            return False
        first = 6 * meta['row'] + meta['col']
        for i in [first] + [k for k in range(30) if k != first]:
            if (i % 6, i // 6) in skip and i != first:
                continue
            if i not in done:
                done[i] = bool(similar(board[i], saved[i], i // 6 == 4))
            if not done[i]:
                return False
        return True
    except (OSError, ValueError, KeyError, TypeError, cv2.error):
        return False


def match(answers, cell, col, row, colour, similar, states=OK_STATES, flagged=None, edge=None, mask=None):
    """The answer note for CELL (90x90 BGR tile at COL, ROW read as COLOUR; None = any colour), or None.

    SIMILAR(cell, small) is the pixel test. STATES: the answered states that count. Returns (note, colour).
    Work order 148 round 2: a PROVISIONAL answer opens the live cell only when mark_guard.live says yes too: the live cell shows the cell of the frame of the question
    (`question` of the answer, from recent()) inside every pixel limit of the guard, and the reader of rule a does not flag the live cell. FLAGGED: a function without arguments, True when the reader flags this cell on the
    live board (turn.ordinary gives it; the default None = nobody asked the reader: a provisional answer is refused). A refusal is written to `answers.guard`.
    Work order 155: EDGE is the state of the live board as turn.ordinary found it (see recent); mark_guard.live asks the edge form of that state against a clean rune (against
    the picture of the question it asks the strict edge line on every board: round 3). The answers must have been judged for this state or a stricter one (`answers.edge`): a
    list that was judged for a looser board state gives no provisional answer.
    Work order 155 round 2 (review 155, H1): mark_guard.live also asks the LIVE cell itself: it must look like a clean rune of the user (`clean` of the answer: the runes that
    recent() read) for this board state. MASK: the pixels that rule a leaves out for this cell (turn.ordinary gives it).
    Round 3 (review 155 round 2, M2): an answer of the USER opens the live cell only when the cell shows the picture that he answered (mark_guard.same_picture, with `question`).
    It is not judged by anything else. A refusal is written to `answers.changed`; another answer of the user for this cell (a newer capture) can still open it."""
    edge = edge_of(edge)
    for a in answers:
        if (a['col'], a['row']) == (col, row) and a['state'] in states and colour in (None, a['colour']):
            small = cv2.resize(a['crop'], (90, 90), interpolation=cv2.INTER_AREA)
            if similar(cell, small):
                if a.get('provisional'):   # work order 76: say so, print one line, log the use
                    import judge_store
                    p = a['provisional']
                    try:
                        import mark_guard
                        if LOOSE.get(getattr(answers, 'edge', None), 0) > LOOSE.get(edge, 0):   # a list without a state (a plain list of a test) was judged with both forms
                            fine, why = False, 'mark guard: the provisional answer was judged for another board state than the one of this board'
                        else:
                            fine, why = mark_guard.live(cell, a.get('question'), row == 4, flagged, **({'edge': edge} if edge else {}), mask=mask,
                                                        rune=(a['colour'].lower(), a['state'], a['clean'].live(a['state'])))
                    except Exception as error:   # the guard itself cannot run: the answer does not count
                        fine, why = False, f'mark guard: it cannot run ({type(error).__name__}: {str(error)[:120]})'
                    if not fine:
                        if isinstance(getattr(answers, 'guard', None), dict):
                            answers.guard[(col, row)] = why
                        print(f'PROVISIONAL answer {str(p.get("key"))[:12]} for cell {col},{row} REFUSED: {why}. It is not used; the cell is asked as an unknown rune', file=sys.stderr)
                        continue
                    judge_store.log_use(a['review'], p, a.get('device_class') or 'unknown', f"it names {a['colour']}/{a['state']} for cell {col},{row}")
                    return (f"PROVISIONAL judge answer {p['model']} (confidence {p['confidence']:.2f}, not confirmed by the user) named {a['colour']}/{a['state']} "
                            f"for this cell at {a['time'].astimezone().isoformat(timespec='seconds')}", a['colour'])
                try:
                    import mark_guard
                    fine, why = mark_guard.same_picture(cell, a.get('question'), row == 4, user=True)
                except Exception as error:   # the comparison cannot run: the answer does not count
                    fine, why = False, f'the live cell cannot be compared with the picture of the question ({type(error).__name__}: {str(error)[:120]})'
                if not fine:
                    if isinstance(getattr(answers, 'changed', None), dict):
                        answers.changed[(col, row)] = why
                    print(f'The answer of the user for cell {col},{row} is NOT USED: {why}. The cell is asked as an unknown rune', file=sys.stderr)
                    continue
                return (f"user answered {a['colour']}/{a['state']} for this cell at {a['time'].astimezone().isoformat(timespec='seconds')}",
                        a['colour'])
    return None
