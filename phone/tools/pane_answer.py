"""Backend of the pi `ask_user` tool (.pi/extensions/ask-user): queue a question, store the answer, learn from it.

  pane_answer.py prepare FRAME --cell COL,ROW            a rune question (the crop is shown to the user)
  pane_answer.py prepare FRAME --decision --question TEXT  a free-text/option decision about a saved screen
  pane_answer.py save --payload FILE                       store the user's answer, then run learn.py
  pane_answer.py judge --key ID [--model M] [--serial S]                the judge model answers the queued rune: a PROVISIONAL answer (work order 76)
  pane_answer.py pending                                   the provisional answers the user has not confirmed yet (of the judge model, and of the phone app: source app)
  pane_answer.py confirm --key ID --verdict correct|wrong  the user confirms (a user answer, trains now) or rejects a provisional answer (judge or app)
  pane_answer.py withdraw --key ID --time TIME --reason TEXT  a saved free-text decision that the user did NOT give stops counting (work order 117)

Both print one JSON document. The answer is stored by review_queue.human_label with source 'user', the same
code path as the review page; no other writer exists. prepare/save never send phone input.
FRAME is a saved 1080x2340 PNG. Use --review/--datasets to work in another folder (tests)."""
import argparse
import json
from pathlib import Path
import hashlib
import sys
import tempfile

import ask_user
import learn
import review_queue as q
import state_examples
from model_store import DATASETS

OPTION_LIMIT = 8


def state_info(review):
    """Title, description and example picture of every rune state, the same source as the review page
    (state_examples.py). The example PNGs are written to a temp folder for the pane form. Never fails the question."""
    try:
        folder = Path(tempfile.gettempdir()) / ('ask-user-states-' + hashlib.sha256(str(Path(review).resolve()).encode()).hexdigest()[:10])
        return state_examples.describe(Path(review), folder)
    except Exception:                      # the question must go on without examples
        return None


def type_info(review):
    """Title and example picture of the six rune types (state_examples.type_examples), for the type step. Never fails."""
    try:
        folder = Path(tempfile.gettempdir()) / ('ask-user-states-' + hashlib.sha256(str(Path(review).resolve()).encode()).hexdigest()[:10])
        pictures = state_examples.type_examples(Path(review), folder)
        return {b: dict(title=state_examples.TYPE_TITLES[b], image=pictures[b]) for b in pictures}
    except Exception:
        return None


def describe(review, key, summary, frame):
    meta = q.item(review, key)
    rows = q.sheet(review)
    prompt = q.QuestionIndex(review).prompt(key, meta)
    existing = None
    row = rows.get(key)
    if row and q.answered(row, prompt):
        existing = ask_user.answer_record(key, meta, row, prompt)
    return dict(key=key, kind=meta['kind'], col=meta.get('col'), row=meta.get('row'), question=prompt,
                crop=str(review / 'items' / key / 'crop.png'), frame=str(frame), summary=str(summary),
                bases=list(q.BASES), states=list(q.STATES), handling=list(q.HANDLING), existing_answer=existing,
                frozen_levels=list(q.FROZEN_LEVELS), races=list(q.RACES),
                state_info=state_info(review) if meta['kind'] == 'cells' and not prompt else None,
                type_info=type_info(review) if meta['kind'] == 'cells' and not prompt else None)


def prepare(frame, cell=None, question=None, review=q.REVIEW):
    frame = Path(frame).resolve()
    if frame.suffix.lower() != '.png' or not frame.is_file():
        raise ValueError('Give a saved PNG frame.')
    if cell is None:                       # a decision about the whole screen: anchored on cell 0,0 like ask_user --question
        if not question or not question.strip():
            raise ValueError('A decision needs a question text.')
        coords, text = ['0,0'], question
    else:
        coords, text = [cell], question    # a rune question may carry an extra question text (a decision about that cell)
    summary, keys = ask_user.ask(frame.parent, coords, image=frame.name, question=text, review=Path(review), reask=True)  # an item that already exists is re-asked (correction)
    return describe(Path(review), keys[0], summary, frame)


def normalise(base, states):
    """(base, states, notes) after the state rules of work order 50: 'normal' means no state, so it is dropped when any
    other state is ticked; a question-mark rune (hidden) has an unknowable type, so the type becomes unknown.
    'monochrome' (black and white, symbol visible) keeps the chosen type."""
    notes = []
    kept = q.drop_normal(states)
    if kept != list(states):
        notes.append('"normal" was dropped: it means no state, and another state is ticked')
    if 'hidden' in kept and base != 'unknown':
        notes.append(f'type set to unknown (was {base or "not chosen"}): a question-mark rune hides its type')
        base = 'unknown'
    return base, kept, notes


def form_from_payload(review, key, payload):
    """Map the user's answers to the form human_label expects (the same fields as the review page)."""
    meta = q.item(review, key)
    prompt = q.QuestionIndex(review).prompt(key, meta)
    remarks = str(payload.get('remarks', '')).strip()
    if prompt:
        answer = str(payload.get('answer', '')).strip()
        if not answer:
            raise ValueError('Give an answer to the question.')
        return dict(answer=answer, question_version=q.prompt_version(prompt), remarks=remarks)
    if meta['kind'] == 'portraits':
        return dict(name=str(payload.get('name', '')).strip(), remarks=remarks)
    states = payload.get('states') or []
    if not isinstance(states, list) or not all(isinstance(s, str) for s in states):
        raise ValueError('states must be a list of state names.')
    base, states, _ = normalise(payload.get('base', ''), states)
    extra = payload.get('extra') or {}
    if not isinstance(extra, dict):
        raise ValueError('extra must be an object.')
    return dict(base=base, state=states, new_state=str(payload.get('new_state', '')),
                handling=payload.get('handling', ''), remarks=remarks, extra=extra)


def save(payload, review=q.REVIEW, datasets=DATASETS, run_learn=True):
    review = q.store(review)
    q.guard_data(datasets)   # the labelled data and models too (review 66 M1)
    key = payload.get('key', '')
    form = form_from_payload(review, key, payload)
    before = q.sheet(review).get(key)                        # the answer this one replaces (a correction), if any
    held = bool(before and before.get('time') and learn.is_held(before))
    answer = q.human_label(review, key, form)               # source 'user': the one code path of the review page
    # From here the answer IS stored. Nothing below may turn that into an error: a later failure is reported as
    # status 'stored' with a text (work order 50 round 2; the tool must never say "not stored" for a stored answer).
    out = dict(status='stored', answer=dict(id=key, base=answer.get('base', ''), states=[s for s in answer.get('state', '').split(';') if s],
                                            handling=answer.get('handling', ''), remarks=answer.get('remarks', ''), question=None, answer=''))
    try:
        meta = q.item(review, key)
        prompt = q.QuestionIndex(review).prompt(key, meta)
        out['answer'] = ask_user.answer_record(key, meta, answer, prompt)
        if not prompt and meta['kind'] != 'portraits':
            out['notes'] = normalise(payload.get('base', ''), payload.get('states') or [])[2]
        if before and q.answered(before, prompt):
            out['replaced'] = dict(label=before.get('label', ''), answer=before.get('answer', ''), time=before.get('time', ''))
        out['hold_lifted'] = held and not learn.is_held(answer)  # a newer answer lifts a learn hold by itself
        reason = learn.state_hold_reason(answer)   # work order 86: stored, but held by the rule of the state names
        if reason:
            out['hold'] = reason
    except Exception as e:
        out['after_error'] = f'{type(e).__name__}: {e}'
    if run_learn:
        try:
            result = learn.learn(review, key, datasets=datasets, background=True, wait=5.0)
            out['learn'] = dict(summary=learn.summary(result), imported=len(result['imported']), refused=result['refused'],
                                conflicts=result['conflicts'], fits=result['fits'], seconds=result['seconds'])
        except Exception as e:
            out['learn_error'] = f'{type(e).__name__}: {e}'
    return out


def judge(key, review=q.REVIEW, model=None, enemy_skill='', cache=None, runner=None, serial=None):
    """The judge model answers the queued rune item KEY. A usable answer is stored as PROVISIONAL (judge_store.py): not a user answer, no
    learning. See judge.provisional_answer for the result."""
    import judge as judge_module
    result = judge_module.provisional_answer(Path(review), key, model, serial=serial, cache=cache, runner=runner, enemy_skill=enemy_skill)
    import judge_policy
    result['mode'] = judge_policy.judge_mode(serial=serial)   # work order 79: the mode in force, for the text that the operator reads
    return result


def judge_mode(serial=None):
    """The judge mode in force for the device that gets the input (judge_policy.judge_mode): the pi tool asks this before it shows the form."""
    import judge_policy
    return judge_policy.judge_mode(serial=serial)


def pending(review=q.REVIEW):
    """The provisional answers that wait for the user, each with its crop, frame, cell and the number of moves that used it. Work order 145: an item with
    `source` 'app' is an answer that the user gave in the phone app (no judge model, no confidence; `origin` names the session folder, the frame and the cell)."""
    import judge_store
    review = Path(review)
    items = []
    for record in judge_store.pending(review):
        try:
            items.append(judge_store.describe(review, record))
        except (OSError, ValueError, KeyError):
            continue   # an item that cannot be read is not shown
    return dict(status='ok', items=items)


def confirm(key, verdict, review=q.REVIEW, datasets=DATASETS, run_learn=True, stamp=None, channel=None):
    """The user's verdict on a provisional answer. 'correct': the answer becomes a USER answer through save() (human_label, then learn.py: it
    trains now). 'wrong': the answer stops counting at once and the moves that used it are listed for the commander; the caller then
    shows the normal form. 'skip': nothing changes. STAMP (the time of the record the user saw) is required for 'correct' and 'wrong': a record that
    changed meanwhile is refused. CHANNEL (pane, page or terminal: where the USER confirmed) is required for 'correct' and goes into the remark.
    A shell command of an operator is none of them: SKILL.md says an agent never runs confirm itself.
    Work order 145: a record of the phone app (who 'app') is settled the same way. 'correct' stores it as the user's answer with a remark that names the app,
    the session folder, the frame and the cell; the result then has `source` 'app'. Until this confirm it trained nothing."""
    import judge_store
    review = Path(review)
    if verdict not in ('correct', 'wrong', 'skip'):
        raise ValueError('verdict must be correct, wrong or skip')
    record = judge_store.load(review).get(key)
    if record is None or record['status'] != 'provisional':
        raise ValueError('There is no open provisional answer for this item.')
    if judge_store.user_row(review, key) is not None:
        raise ValueError('The user has already answered this item.')
    if verdict == 'skip':
        return dict(status='skipped', key=key)
    judge_store.check_stamp(record, stamp)
    if verdict == 'correct' and channel not in judge_store.CHANNELS:
        raise ValueError(f'correct needs the channel where the user confirmed: {", ".join(judge_store.CHANNELS)}')
    app = judge_store.is_app(record)
    if verdict == 'wrong':
        hits = judge_store.mark_wrong(review, key)
        out = dict(status='wrong', key=key, flagged=[dict(run=h.get('run'), turn=h.get('turn'), time=h.get('time')) for h in hits])
        if app:
            out['source'] = judge_store.APP
        return out
    out = save(judge_store.confirm_form(record, channel), review, datasets, run_learn)
    out['confirmed'] = key
    if app:
        out['source'] = judge_store.APP
    return out


def judge_store_channels():
    import judge_store
    return judge_store.CHANNELS


def main(argv=None, out=None):
    out = out or sys.stdout
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='cmd', required=True)
    a_ = sub.add_parser('prepare')
    a_.add_argument('frame')
    group = a_.add_mutually_exclusive_group(required=True)
    group.add_argument('--cell', metavar='COL,ROW')
    group.add_argument('--decision', action='store_true')
    a_.add_argument('--question')
    s_ = sub.add_parser('save')
    s_.add_argument('--payload', type=Path, required=True, help='JSON file: key plus base/states/handling/remarks, answer or name')
    s_.add_argument('--no-learn', action='store_true')
    j_ = sub.add_parser('judge')
    j_.add_argument('--key', required=True)
    j_.add_argument('--model')
    j_.add_argument('--enemy-skill', default='')
    j_.add_argument('--cache', type=Path)
    j_.add_argument('--serial', help='the serial of the device that gets the input (default: TOS_SERIAL; none = phone)')
    m_ = sub.add_parser('judge-mode', help='print the judge mode in force (work order 79)')
    m_.add_argument('--serial', help='the serial of the device that gets the input (default: TOS_SERIAL; none = phone)')
    p_ = sub.add_parser('pending')
    c_ = sub.add_parser('confirm')
    c_.add_argument('--key', required=True)
    c_.add_argument('--verdict', required=True, choices=('correct', 'wrong', 'skip'))
    c_.add_argument('--no-learn', action='store_true')
    c_.add_argument('--stamp', help='the time of the record (judge or app) that the user saw (from `pending`); a changed record is refused')
    c_.add_argument('--channel', choices=judge_store_channels(), help='where the USER confirmed (pane, page, terminal); needed for correct')
    w_ = sub.add_parser('withdraw')
    w_.add_argument('--key', required=True)
    w_.add_argument('--time', required=True, help='the time of the saved answer; another time is refused')
    w_.add_argument('--reason', required=True)
    for sp in (a_, s_, j_, p_, c_, w_):
        sp.add_argument('--review', type=Path, default=q.REVIEW)
        sp.add_argument('--datasets', type=Path, default=DATASETS)
    a = p.parse_args(argv)
    try:
        if a.cmd == 'prepare':
            result = prepare(a.frame, None if a.decision else a.cell, a.question, a.review)
        elif a.cmd == 'judge':
            result = judge(a.key, a.review, a.model, a.enemy_skill, a.cache, serial=a.serial)
        elif a.cmd == 'judge-mode':
            result = judge_mode(a.serial)
        elif a.cmd == 'pending':
            result = pending(a.review)
        elif a.cmd == 'withdraw':
            row = q.withdraw(a.review, a.key, a.time, a.reason)
            result = dict(status='withdrawn', key=a.key, who=row['who'], answer=row['answer'], remarks=row['remarks'])
        elif a.cmd == 'confirm':
            result = confirm(a.key, a.verdict, a.review, a.datasets, not a.no_learn, a.stamp, a.channel)
        else:
            result = save(json.loads(a.payload.read_text(encoding='utf-8')), a.review, a.datasets, not a.no_learn)
    except (ValueError, OSError, KeyError, RuntimeError) as e:
        print(json.dumps(dict(status='error', error=str(e)), ensure_ascii=False), file=out)
        return 1
    print(json.dumps(result, ensure_ascii=False), file=out)
    return 0


if __name__ == '__main__':
    import io
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8')
    sys.exit(main())
