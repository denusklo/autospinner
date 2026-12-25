"""Prepare a question from a saved screen and exit. Does not operate the phone.

With --wait the tool then polls the user's answers on the review page (labels.csv, user-verified answers only)
and prints them as JSON when every item of the question is answered. 'ask_user.py wait QUESTION' does the same
for a question that already exists. Exit codes of the waiting modes: 0 answered, 2 timeout (report and stop),
1 error or conflict, 3 PROVISIONAL (see below). Never use it while a battle timer or a freeze is running.

Judge (work order 76, 79), mode off | first | after:SECONDS. The mode comes from judge-policy.json per device class (the serial that gets
the input: --serial, else TOS_SERIAL, none = phone; emulator and fake phone: first, phone: after:90). The environment variable ASK_USER_JUDGE of
this process and the --judge option override it. The line "Judge mode: ..." on stderr says which mode is in force and why. With --wait on a plain rune
question: `first` asks the judge model at once; `after:N` waits N seconds for the user and then asks the judge. A usable judge answer is
printed as {"status": "provisional", ...} with exit 3: it is NOT a user answer, trains nothing, is listed for the user (`ask_user.py confirm`)
and what it may open is decided by the policy of the device class (judge-policy.json). A judge `unknown` (or an error) changes nothing:
the wait goes on as today. A decision, a card and a question with a text are never judged.

  ask_user.py confirm [--list] [--key ID --verdict correct|wrong|skip]   the user confirms the provisional answers (picture in the terminal)"""
import argparse
import json
import math
import os
from pathlib import Path
import re
import sys
import time
from hashlib import sha256

from build_portrait_dataset import ARCHIVE, center, label_detail, portrait, screen
from feedback import local, record
import review_queue as q
from review_queue import (store, CARD_PROMPT, RUNE_PROMPT, REVIEW, QuestionIndex, answered, item, normalize_lines,
                          prompt_version, register, sheet, state_names)
from rune_data import cells, digest, frame


def ask(run, coords, *, card=False, image=None, detail=None, slot='', center_y=None, layout='detail', review=REVIEW, question=None, deferred=False, reask=False):
    # reask: ask again about ONE item that is already in the queue (a correction); the pane tool pre-fills the saved answer.
    review=store(review)
    run=run.resolve()
    if not coords or len(set(coords))!=len(coords) or (card and len(coords)!=1): raise ValueError('Specify distinct cells or one card.')
    image=local(run,image or ('grid.png' if card else 'ref.png')); h=digest(image)
    im=screen.read_frame(image) if card else frame(image,True); files={'grid' if card else 'pre':str(image)}
    origin=run.relative_to(ARCHIVE).parts[0] if run!=ARCHIVE and run.is_relative_to(ARCHIVE) else run.name
    base=dict(run=origin,frame=h,flags=['ask-user'],files=files,auto=None)
    if deferred:
        base['flags'].append('batch')
    if question is not None:
        if len(coords)!=1 or not question.strip() or len(question)>3000: raise ValueError('Use one cell and a nonempty question of up to 3,000 characters.')
        base['question']=question.strip()
    if card:
        base.update(kind='portraits',ocr=None,slot=str(slot or ''))
        if detail:
            d=local(run,detail); files['detail']=str(d); base['detail_hash']=digest(d)
            if not deferred:  # A pending batch already rejected the OCR identity. Do not prefill that name.
                try: base['ocr']=label_detail(screen.engine(),screen.read_frame(d),layout)['ocr_name']
                except ValueError: pass  # The user can still name an unreadable portrait.
    else:
        base.update(kind='cells',file_hashes={'pre':h}); crops=list(cells(im))
    keys=[]
    for xy in coords:
        if not re.fullmatch(r'[0-5],[0-6]',xy): raise ValueError('Use zero-based column,row.')
        x,y=map(int,xy.split(',')); info=dict(base,col=x,row=y)
        if card: crop=portrait(im,x,y,center_y); info['center_y']=center(x,y,center_y)[1]
        else:
            if y>4: raise ValueError('Rune rows are 0..4.')
            crop=crops[6*y+x]
        keys.append(record(review,crop,info))
    fol=review/'questions'; fol.mkdir(exist_ok=True)
    summary=fol/('question-'+sha256(' '.join(keys).encode()).hexdigest()[:24]+'.md')
    if question is None and not reask and not summary.exists() and set(keys).intersection(sheet(review)):
        raise ValueError('Restore the original question summary before collecting this item again.')
    lines=['# Recognition question','',('Review this slot with the batch.' if deferred else 'Stop input until the user answers.'),'',f'[Full screen]({image.as_uri()})','']
    for xy,key in zip(coords,keys):
        lines+= [f'- {xy}: [crop](../items/{key}/crop.png) | [highlighted screen](http://127.0.0.1:8765/?id={key}). '+
                  (base.get('question') or (CARD_PROMPT if card else RUNE_PROMPT))]
    if not summary.exists(): summary.write_text('\n'.join(lines)+'\n',encoding='utf-8')
    register(review,keys)
    return summary,keys


DEFAULT_TIMEOUT, MAX_TIMEOUT = 900.0, 86400.0
DEFAULT_POLL, MIN_POLL, MAX_POLL = 2.0, 0.2, 60.0


class WaitError(Exception):
    """An error or a conflict while waiting (exit 1): never a timeout, never a guess."""


def question_file(review, ref):
    """The summary file of an existing question. REF is its path, its file name, 'question-<24 hex>' or the 24 hex."""
    folder = (review / 'questions').resolve()
    text = str(ref).strip()
    if re.fullmatch(r'[0-9a-f]{24}', text):
        text = 'question-' + text
    if re.fullmatch(r'question-[0-9a-f]{24}', text):
        text += '.md'
    path = Path(text)
    if path.parent != Path('.'):
        path = path.resolve()
        if path.parent != folder:
            raise WaitError('The question is not in this review folder.')
    else:
        path = folder / path.name
    if not re.fullmatch(r'question-[0-9a-f]{24}\.md', path.name):
        raise WaitError('Not a question file name.')
    if path.is_symlink() or not path.is_file():
        raise WaitError(f'No such question: {path.name}')
    return path


def question_keys(path):
    """The item IDs of a question summary, checked like the review page checks it (the ID must match the items)."""
    try:
        doc = normalize_lines(path.read_bytes().decode('utf-8-sig'))
    except (OSError, UnicodeDecodeError) as e:
        raise WaitError(f'Cannot read {path.name}: {e}')
    keys = [m[1] for m in QuestionIndex.marker.finditer(doc)]
    if not keys or len(set(keys)) != len(keys) or path.stem != 'question-' + prompt_version(' '.join(keys))[:24]:
        raise WaitError(f'Damaged question summary: {path.name}')
    return keys


def validate_answer(review, key, meta, prompt, row, index):
    """An answered row is not yet a usable answer. Check it like the review page does before it is returned:
    the cited image and the review crop against the item, the recognition fields against each other, and (for
    a rune) that no later or conflicting answer to the same sample exists. Raises WaitError for each conflict."""
    import review_ui
    from datetime import datetime
    import labelled
    try:
        when = datetime.fromisoformat(row.get('time') or '')
        if when.utcoffset() is None:
            raise ValueError('Missing answer time offset.')
        if prompt:  # a decision: the free-text answer
            if row.get('label') or not (row.get('answer') or '').strip() or len(row['answer']) > 3000:
                raise ValueError('Inconsistent decision answer.')
            return
        labelled.require_item_evidence(review, meta, row.get('evidence'))  # the cited image is the item's own image
        review_ui.local_crop(review, key, meta)  # the review crop exists and still has its recorded pixels
        if meta['kind'] == 'cells':
            base, handling, state = row.get('base'), row.get('handling'), row.get('state') or ''
            if (row.get('who') != 'user' or base not in q.BASES or handling not in q.HANDLING
                    or row.get('label') != q.rune_label(base, state)):
                raise ValueError('Incomplete or inconsistent user answer.')
            for name in q.state_names(state):
                labelled.text(name, 80)
            if not labelled.current_rune_page(review, row, meta, index):
                raise ValueError('A later answer to the same rune supersedes this one. Ask again or wait for that question.')
        else:
            label = row.get('label') or ''
            if not label.strip() or len(label) > 160 or not label.isprintable():
                raise ValueError('Inconsistent card name.')
    except (OSError, ValueError, KeyError, RuntimeError) as e:
        raise WaitError(f'Answer for {key} is not usable: {e}')


def answer_record(key, meta, row, prompt):
    """What the user answered, for the agent: label, states, handling, remarks (and the free-text answer)."""
    try:
        states = state_names(row['state']) if row.get('state') else []
    except ValueError as e:
        raise WaitError(f'Invalid saved state for {key}: {e}')
    record = dict(id=key, col=meta.get('col'), row=meta.get('row'), kind=meta.get('kind'), question=prompt or None,
                  label=row.get('label', ''), base=row.get('base', ''), states=states, handling=row.get('handling', ''),
                  remarks=row.get('remarks', ''), answer=row.get('answer', ''), who=row['who'], time=row['time'],
                  extra=q.read_extra(row.get('extra', '')))
    reason = q.state_hold(row.get('state'), row.get('handling')) if row.get('who') == 'user' and not row.get('answer') else None
    if reason:   # work order 86 (review round 2): an answer from the review page says HELD to the agent too (stored, not trained, no gate rule)
        record['hold'] = reason
    return record


def wait_for_answers(review, keys, timeout=DEFAULT_TIMEOUT, poll=DEFAULT_POLL, sleep=time.sleep, clock=time.monotonic):
    """Poll the review answers until every item is answered BY THE USER (review_queue.answered: who 'user',
    a time, and the right source and evidence; an automatic or stale label is never an answer) and every answer
    passes validate_answer. The effective prompt of each item is fixed at the first poll: a prompt that changes
    while waiting is a conflict, never a new question. Returns ('answered', answers, []) or
    ('timeout', answered, pending_ids): exit 2 is reserved for items that are not answered. Raises WaitError for
    an error or conflict, also for a storage error that is still there at the end: a read error is not a user who
    did not answer. A transient file error (the sheet is replaced atomically) is retried and forgotten after the
    next successful read."""
    deadline = clock() + timeout
    last = None
    prompts = {}
    while True:
        done = {}
        try:
            rows = sheet(review)
            index = QuestionIndex(review)
            for key in keys:
                try:
                    meta = item(review, key)
                    prompt = index.prompt(key, meta)
                except ValueError as e:
                    raise WaitError(f'Item {key}: {e}')
                except OSError as e:
                    raise WaitError(f'Item {key} is missing: {e}')
                if key in prompts and prompts[key] != prompt:
                    raise WaitError(f'Item {key}: the question changed while waiting.')
                prompts.setdefault(key, prompt)
                if key not in rows:
                    raise WaitError(f'Item {key} is not in the review queue.')
                if answered(rows[key], prompt):
                    validate_answer(review, key, meta, prompt, rows[key], index)
                    done[key] = answer_record(key, meta, rows[key], prompt)
            last = None  # a successful read clears an earlier storage error
            if len(done) == len(keys):
                return 'answered', [done[k] for k in keys], []
        except WaitError:
            raise
        except ValueError as e:
            raise WaitError(f'Review data is inconsistent: {e}')
        except OSError as e:
            last = repr(e)  # a transient lock while the sheet is replaced: try again
            done = {}
        if clock() >= deadline:
            if last is not None:
                raise WaitError(f'Cannot read the review data: {last}')
            return 'timeout', list(done.values()), [k for k in keys if k not in done]
        sleep(max(0.0, min(poll, deadline - clock())))


def check_wait_options(timeout, poll):
    if not (isinstance(timeout, (int, float)) and math.isfinite(timeout) and 0 < timeout <= MAX_TIMEOUT):
        raise WaitError(f'--timeout must be a finite number of seconds, above 0 and at most {MAX_TIMEOUT:g}.')
    if not (isinstance(poll, (int, float)) and math.isfinite(poll) and MIN_POLL <= poll <= MAX_POLL):
        raise WaitError(f'--poll must be a finite number of seconds from {MIN_POLL:g} to {MAX_POLL:g}.')


PROVISIONAL_NOTE = ('PROVISIONAL: a judge model reading, NOT a user answer. It trains nothing and the user has not confirmed it. '
                    'Whether a move may use it is decided by the pre-touch policy of the device class (judge-policy.json); on a real phone '
                    'only a plain normal rune whose colour the reader confirms counts, and on every device only a picture that passes the mark guard '
                    '(a clean rune that the user confirmed, docs/game/judge.md). Do not report it to the user as their answer.')


def judge_all(review, keys, model=None, enemy_skill='', runner=None, cache=None, serial=None):
    """Ask the judge about every item of KEYS. Returns the provisional payload (list of answers) only when EVERY item got a usable answer
    AND each answer counts on this device class (judge-policy.json), else None: an unknown, an invalid reply, an error, a refusal (the user
    settled the item), a partial result or an answer that does not count (a real phone, a low confidence) changes nothing and the wait goes on
    with the user. A usable answer is stored as provisional even when it does not count (the user confirms it later). With several items,
    answers that were already stored stay stored (and listed for the user) when a later item has none. If the user already answered an
    item, nobody is asked."""
    import judge
    import judge_store
    answers = []
    try:
        if any(judge_store.user_row(review, key) is not None for key in keys):
            return None
        for key in keys:
            r = judge.provisional_answer(review, key, model, serial=serial, cache=cache, runner=runner, enemy_skill=enemy_skill)
            print(f'judge {key[:12]}: {r["status"]}' + (f' ({r.get("reason")})' if r.get('reason') else ''), file=sys.stderr, flush=True)
            if r['status'] != 'provisional':
                return None
            if not r['policy']['counts']:
                print(f'judge {key[:12]}: the answer is stored for the user to confirm, but it does not count on this device '
                      f'({r["policy"]["device_class"]}: {r["policy"]["reason"]}); the wait goes on with the user', file=sys.stderr, flush=True)
                return None
            usage = r.get('usage') or {}
            print(f'judge {key[:12]}: {r["model"]} {usage.get("input", 0) + usage.get("cache_read", 0) + usage.get("cache_write", 0)} tokens in, '
                  f'{usage.get("output", 0)} out, ${usage.get("cost", 0):.3f}' + (' (cached)' if r.get('cached') else ''), file=sys.stderr, flush=True)
            meta = item(review, key)
            answers.append(dict(id=key, col=meta.get('col'), row=meta.get('row'), kind=meta.get('kind'), provisional=True, who=r['who'],
                                base=r['answer']['base'], states=r['answer']['states'], handling=r['answer']['handling'],
                                confidence=r['answer']['confidence'], reason=r['answer']['reason'], policy=r['policy']))
    except (ValueError, OSError, RuntimeError, KeyError) as error:
        print(f'judge failed: {error}; the wait goes on with the user', file=sys.stderr, flush=True)
        return None
    return answers


def finish(review, summary, keys, timeout, poll, out, judge_mode=('off', 0), judge=None, mode_line=''):
    """Wait and print the JSON result. Returns the exit code: 0 answered, 2 timeout, 3 provisional (work order 76).
    JUDGE_MODE (kind, seconds) as judge_store.parse_mode; JUDGE() returns the provisional answers or None."""
    check_wait_options(timeout, poll)
    kind, seconds = judge_mode
    def provisional():
        answers = judge() if judge else None
        if answers is None:
            return None
        print(json.dumps(dict(status='provisional', question=summary.name, note=PROVISIONAL_NOTE, judge_mode=mode_line, answers=answers), indent=1, ensure_ascii=True), file=out)
        return 3
    if kind == 'first' and judge:
        code = provisional()
        if code is not None:
            return code
    elif kind == 'after' and judge and seconds <= timeout:   # work order 79 round 2 (review 79 L4): the judge answers only after the FULL idle time; a shorter wait never asks it
        first = seconds
        print(f'Waiting {first:g} s for the user; then the judge model answers (provisional).', file=sys.stderr, flush=True)
        status, answers, pending = wait_for_answers(review, keys, first, poll)
        if status == 'answered':
            print(json.dumps(dict(status='answered', question=summary.name, answers=answers), indent=1, ensure_ascii=True), file=out)
            return 0
        code = provisional()
        if code is not None:
            return code
        timeout -= first
        if timeout <= 0:
            print(json.dumps(dict(status='timeout', question=summary.name, answered=[a['id'] for a in answers], pending=pending), indent=1, ensure_ascii=True), file=out)
            print('Timeout: the user has not answered. Report this and stop; do not continue without the answer.', file=sys.stderr)
            return 2
    print(f'Waiting for the user to answer {len(keys)} item(s) of {summary.name} on http://127.0.0.1:8765 '
          f'(timeout {timeout:g} s, poll {poll:g} s).', file=sys.stderr, flush=True)
    status, answers, pending = wait_for_answers(review, keys, timeout, poll)
    if status == 'answered':
        print(json.dumps(dict(status='answered', question=summary.name, answers=answers), indent=1, ensure_ascii=True),
              file=out)
        return 0
    print(json.dumps(dict(status='timeout', question=summary.name, answered=[a['id'] for a in answers],
                          pending=pending), indent=1, ensure_ascii=True), file=out)
    print('Timeout: the user has not answered. Report this and stop; do not continue without the answer.',
          file=sys.stderr)
    return 2


class UsageError(Exception):
    pass


class OneParser(argparse.ArgumentParser):
    """A parser whose errors exit 1 (exit 2 means timeout in the waiting modes)."""

    def error(self, message):
        raise UsageError(message)


def _choose(stdin, out, title, options, many=False):
    """Ask for one (or several, comma separated) of OPTIONS by number or name. Returns the choice (a list when MANY) or None at the end of input."""
    print(title, file=out)
    for n, name in enumerate(options, 1):
        print(f'  {n:2d} {name}', file=out)
    while True:
        print('> ', end='', file=out, flush=True)
        line = stdin.readline()
        if not line:
            return None
        picked = []
        for part in [x.strip() for x in line.split(',') if x.strip()]:
            if part.isdigit() and 1 <= int(part) <= len(options):
                picked.append(options[int(part) - 1])
            elif part in options:
                picked.append(part)
            else:
                picked = None
                break
        if picked and (many or len(picked) == 1):
            return picked if many else picked[0]
        print('Give the number or the name' + (' (several: separate with commas)' if many else '') + '.', file=out)


def confirm_main(argv, out, stdin, runner=None):
    """`ask_user.py confirm`: the user confirms or rejects the PROVISIONAL judge answers (work order 76).
    --list prints them as JSON; --key ID --verdict wrong|skip --stamp TIME settles one without a terminal (TIME from --list; for wrong,
    --base/--states/--handling give the user's own answer, else the item stays open for the review page or the pane form); without both
    the terminal asks, with the crop drawn in block characters. Correct exists ONLY in the terminal dialog, and only when stdin is a real
    terminal (work order 76 round 2: no command line turns a judge answer into the user's answer; an agent never runs this command itself).
    Correct becomes a user answer and trains now (the normal learn path); wrong stops the answer at once and lists the moves that used it
    (judge_store.mark_wrong, provisional-flagged.jsonl).
    Work order 145: the list also holds the answers that the user gave in the phone app (source app: no judge model, no confidence). Each such answer is
    shown as an answer of the app, with its session folder, frame and cell, and is settled by the same keys."""
    import blocks
    import judge_store
    import pane_answer
    from model_store import DATASETS
    p = OneParser(prog='ask_user.py confirm', description=confirm_main.__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--list', action='store_true')
    p.add_argument('--key')
    p.add_argument('--verdict', choices=('wrong', 'skip'))
    p.add_argument('--stamp', help='the time of the record (judge or app) that the user saw (--list); needed for wrong')
    p.add_argument('--base')
    p.add_argument('--states', help='the own states of the user for a wrong answer, separated by commas')
    p.add_argument('--handling')
    p.add_argument('--remarks', default='')
    p.add_argument('--review', type=Path, default=REVIEW)
    p.add_argument('--datasets', type=Path, default=DATASETS)
    p.add_argument('--no-learn', action='store_true')
    p.add_argument('--cols', type=int, default=26)
    p.add_argument('--plain', action='store_true', help='block shades without colour codes')
    try:
        a = p.parse_args(argv)
        review = a.review
        if a.list:
            print(json.dumps(pane_answer.pending(review), ensure_ascii=False, indent=1), file=out)
            return 0
        learn = not a.no_learn

        def wrong_answer(key, base, states, handling, remarks):
            """The user's own answer after 'wrong': stored through the normal path (save)."""
            return pane_answer.save(dict(key=key, base=base, states=states, handling=handling, remarks=remarks), review, a.datasets, learn)
        if a.key or a.verdict:
            if not (a.key and a.verdict):
                raise UsageError('--key and --verdict go together.')
            result = pane_answer.confirm(a.key, a.verdict, review, a.datasets, learn, a.stamp)
            if a.verdict == 'wrong' and a.base:
                states = [x.strip() for x in (a.states or '').split(',') if x.strip()]
                result['user_answer'] = wrong_answer(a.key, a.base, states, a.handling or '', a.remarks)
            print(json.dumps(result, ensure_ascii=False), file=out)
            return 0
        shown = pane_answer.pending(review)['items']
        if not shown:
            print('No provisional judge answers wait for you.', file=out)
            return 0
        from_app = sum(1 for item_ in shown if item_.get('source') == 'app')
        counted = (f'{len(shown)} provisional judge answer(s).' if not from_app else
                   f'{len(shown)} provisional answer(s): {len(shown) - from_app} of the judge model, {from_app} of the phone app (your own answers there, not confirmed yet).')
        print(f'{counted} [c] correct (becomes your answer and trains), [w] wrong (you answer), [s] skip, [q] quit.', file=out)
        counts = dict(correct=0, wrong=0, skip=0)
        for n, item_ in enumerate(shown, 1):
            print(f'\n--- {n} of {len(shown)}: column {item_["col"]}, row {item_["row"]}   frame {item_["frame"]}', file=out)
            try:
                print('\n'.join(blocks.render(item_['crop'], a.cols, max(4, a.cols // 2), color=not a.plain)), file=out)
            except (OSError, ValueError) as error:
                print(f'(the crop cannot be drawn: {error}; open {item_["crop"]})', file=out)
            of_app = item_.get('source') == 'app'
            if of_app:   # work order 145: the user's own answer from the phone app: no judge model, no confidence, nothing that a judge was told
                print(f'app says (your answer in the phone app, not a judge): type {item_["base"]}; states {", ".join(item_["states"])}; handling {item_["handling"]}', file=out)
                print(f'{item_["origin"]}; moves that used it so far: {item_["uses"]}', file=out)
            else:
                print(f'judge {item_["model"]} says: type {item_["base"]}; states {", ".join(item_["states"])}; handling {item_["handling"]}', file=out)
                print(f'confidence {item_["confidence"]:.2f}; reason: {item_["reason"]}; moves that used it so far: {item_["uses"]}', file=out)
                print('the judge was told: ' + (item_.get('enemy_skill') or '(only the pictures and the fixed rules; no enemy skill text)'), file=out)
            while True:
                print('[c]orrect / [w]rong / [s]kip / [q]uit > ', end='', file=out, flush=True)
                line = stdin.readline()
                if not line:
                    line = 'q'
                choice = line.strip().lower()[:1]
                if choice == 'c' and not stdin.isatty():
                    print(('Correct makes the answer of the app YOUR confirmed answer (it trains then)' if of_app else 'Correct turns the judge answer into YOUR answer')
                          + ': it needs a real terminal and you at the keyboard. Not accepted here.', file=out)
                    continue
                if choice in ('c', 'w', 's', 'q'):
                    break
            if choice == 'q':
                break
            if choice == 's':
                counts['skip'] += 1
                continue
            if choice == 'c':
                pane_answer.confirm(item_['key'], 'correct', review, a.datasets, learn, item_['stamp'], 'terminal')
                counts['correct'] += 1
                print('Stored as YOUR answer.', file=out)
                continue
            flagged = pane_answer.confirm(item_['key'], 'wrong', review, a.datasets, learn, item_['stamp'])
            counts['wrong'] += 1
            if flagged['flagged']:
                print(f'{len(flagged["flagged"])} move(s) used this answer; they are listed for the commander.', file=out)
            import review_queue as rq
            base = _choose(stdin, out, 'Your rune type:', list(rq.BASES))
            states = _choose(stdin, out, 'Your rune states (several: separate with commas):', [x for x in rq.STATES if x != 'new'], many=True) if base else None
            handling = _choose(stdin, out, 'Your handling:', list(rq.HANDLING)) if states else None
            if not (base and states and handling):
                print('No answer given: the item stays open for the review page or the pane form.', file=out)
                break
            wrong_answer(item_['key'], base, states, handling, a.remarks)
            print('Stored as YOUR answer.', file=out)
        print(f'Done: {counts["correct"]} correct, {counts["wrong"]} wrong, {counts["skip"]} skipped.', file=out)
        return 0
    except (UsageError, WaitError, ValueError, OSError, RuntimeError) as e:
        print(json.dumps(dict(status='error', error=str(e)), ensure_ascii=True), file=out)
        print(f'Error: {e}', file=sys.stderr)
        return 1


def _help(topic):
    import sys
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8', errors='replace')
    return (Path(__file__).resolve().parents[2]/'.agents/skills/tos-phone-tour/scripts/help'/f'{topic}.txt').read_text(encoding='utf-8')


def main(argv=None, out=None, judge_runner=None, stdin=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    out = out or sys.stdout
    if argv and argv[0] == 'confirm':
        return confirm_main(argv[1:], out, stdin or sys.stdin, judge_runner)
    waiting = bool(argv) and (argv[0] == 'wait' or any(
        a in ('--wait', '--timeout', '--poll') or a.startswith(('--timeout=', '--poll=')) for a in argv))

    def judge_options(parser):
        parser.add_argument('--judge', metavar='MODE', help='off | first | after:SECONDS (default: the environment variable ASK_USER_JUDGE of this process, else the policy of the device class in judge-policy.json)')
        parser.add_argument('--judge-model', metavar='MODEL', help='the judge model (default: ASK_USER_JUDGE_MODEL, else judge.DEFAULT_MODEL)')
        parser.add_argument('--enemy-skill', default='', help='the enemy skill text of the wave, for the judge')
        parser.add_argument('--serial', metavar='SERIAL', help='the serial of the device that gets the input; it decides the device class (default: TOS_SERIAL; none = a real phone)')

    def judge_setup(a, review, keys, judgeable):
        """(mode, judge callable, mode line) of this call (work order 79: the mode comes from the policy of the device class; ASK_USER_JUDGE and --judge
        override it). The line says which mode is in force and why; it is printed on stderr. A wrong mode text is said and means off (no judge)."""
        import judge_policy
        info = judge_policy.judge_mode(serial=a.serial, flag=a.judge)
        if info['warning']:
            print(f'Warning: {info["warning"]}. The judge stays off.', file=sys.stderr)
        line = info['line']
        if not judgeable:
            line += '; this question is never judged (a decision, a card and a question with a text are for the user)'
        print(line, file=sys.stderr, flush=True)
        if info['kind'] == 'off' or not judgeable:
            return ('off', 0), None, line
        return (info['kind'], info['seconds']), (lambda: judge_all(review, keys, a.judge_model, a.enemy_skill, judge_runner, serial=a.serial)), line
    Parser = OneParser if waiting else argparse.ArgumentParser
    try:
        if argv and argv[0] == 'wait':
            p = Parser(prog='ask_user.py wait', description='Wait for the answers of an existing question.')
            p.add_argument('question', help='question file, its name, or its ID')
            p.add_argument('--review', type=Path, default=REVIEW)
            p.add_argument('--timeout', type=float, default=DEFAULT_TIMEOUT)
            p.add_argument('--poll', type=float, default=DEFAULT_POLL)
            judge_options(p)
            a = p.parse_args(argv[1:])
            review = a.review.resolve()
            check_wait_options(a.timeout, a.poll)
            summary = question_file(review, a.question)
            keys = question_keys(summary)
            try:
                plain = all(not item(review, k).get('question') and item(review, k).get('kind') == 'cells' for k in keys)
            except (OSError, ValueError, KeyError):
                plain = False   # an unreadable item: the wait reports it; no judge
            mode, judge, line = judge_setup(a, review, keys, plain)
            return finish(review, summary, keys, a.timeout, a.poll, out, mode, judge, line)
        p = Parser(epilog=_help('states'), formatter_class=argparse.RawDescriptionHelpFormatter, description=__doc__)
        p.add_argument('run', type=Path)
        p.add_argument('cells', nargs='*')
        p.add_argument('--card', metavar='COL,ROW')
        p.add_argument('--image')
        p.add_argument('--detail')
        p.add_argument('--slot')
        p.add_argument('--center-y', type=int)
        p.add_argument('--layout', choices=('popup', 'detail'), default='detail')
        p.add_argument('--question', help='Ask for a free-text decision, not a recognition label.')
        p.add_argument('--wait', action='store_true',
                       help='after creating the question, wait for the user answers and print them as JSON '
                            '(exit 0; 2 on timeout; 1 on error)')
        p.add_argument('--timeout', type=float, default=DEFAULT_TIMEOUT, metavar='SEC')
        p.add_argument('--poll', type=float, default=DEFAULT_POLL, metavar='SEC')
        p.add_argument('--review', type=Path, default=REVIEW, help='review folder (default: phone/datasets/review)')
        judge_options(p)
        a = p.parse_args(argv)
        if bool(a.card) == bool(a.cells):
            p.error('Specify CELL... or --card COL,ROW.')
        if not a.card and (a.detail or a.slot or a.center_y is not None):
            p.error('Card options require --card.')
        if not a.wait and any(x in ('--timeout', '--poll') or x.startswith(('--timeout=', '--poll=')) for x in argv):
            p.error('--timeout and --poll need --wait.')
        if a.wait:
            check_wait_options(a.timeout, a.poll)
        review = a.review.resolve() if a.review != REVIEW else REVIEW
        summary, keys = ask(a.run, [a.card] if a.card else a.cells, card=bool(a.card), image=a.image,
                            detail=a.detail, slot=a.slot, center_y=a.center_y, layout=a.layout,
                            question=a.question, review=review)
        if not a.wait:
            print(summary, file=out)
            return 0
        print(summary, file=sys.stderr, flush=True)
        mode, judge, line = judge_setup(a, review, keys, not a.card and a.question is None)
        return finish(review, summary, keys, a.timeout, a.poll, out, mode, judge, line)
    except (WaitError, UsageError, ValueError, OSError) as e:
        if waiting:  # the waiting modes always answer in JSON on stdout
            print(json.dumps(dict(status='error', error=str(e)), ensure_ascii=True), file=out)
        print(f'Error: {e}', file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        if waiting:
            print(json.dumps(dict(status='error', error='interrupted')), file=out)
        return 1


if __name__ == '__main__':
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8', errors='replace')   # the block picture needs UTF-8 also on a pipe
    sys.exit(main())
