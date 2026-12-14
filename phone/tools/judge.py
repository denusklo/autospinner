"""A judge model answers a rune question first; the user confirms later (work order 76). Sends no phone input.

  judge.py ask --frame PNG --cell C,R --model MODEL [--question TEXT --options A B ...] [--enemy-skill TEXT] [--store]
  judge.py benchmark --review DIR --model MODEL [MODEL ...] [--out DIR] [--cache DIR]     the user's own answers as ground truth
  judge.py report --out DIR                                                              the report from saved benchmark results
  judge.py pending | flagged | policy [--review DIR]                                      the lists a user or the commander reads

The judge gets: the crop of the rune, the whole board with the rune boxed, the contact sheet of all rune types and states with their
names (state_examples.py --sheet; for the benchmark the sheet never shows the crop that is judged), the hint text of every state, the
enemy skill text of the wave when given, and the rules: `unknown` is the right answer when the picture does not decide it, and never
infer an answer from what would be convenient for the move. The reply is JSON: type, states, handling, confidence 0 to 1, a reason of one
sentence, or unknown. The model is a pi subprocess (`pi -p --mode json --no-tools`, one call per question, the pictures as @files).

Answers are cached per model and crop hash (and the question, options and enemy skill text): a repeat costs nothing. A judge answer is
only PROVISIONAL (judge_store.py): it is not a user answer, it does not train the classifier, and what it may open is decided by
judge-policy.json per device class (judge_policy.py). A free-text question (--question) is advisory only and is never stored.
"""
import argparse
import csv
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

import review_queue as q

PROMPT_VERSION = 'wo76-2'
DEFAULT_MODEL = os.environ.get('ASK_USER_JUDGE_MODEL') or 'anthropic/claude-opus-5-5'
DEFAULT_THINKING = 'medium'
CALL_TIMEOUT = 240
FIXTURES = Path(__file__).resolve().with_name('fixtures') / 'judge-benchmark'
MAX_REASON = 600

SYSTEM = """You read ONE rune of the mobile game Tower of Saviors from pictures. You answer with ONE JSON object and nothing else.
Rules:
- "unknown" is the right answer when the pictures do not decide the type or the state. Use it. A wrong answer costs much more than "unknown".
- Never infer an answer from what would be convenient for the move, from what is common, or from the enemy skill. Answer only what you can SEE in the pictures.
  The enemy skill text may help you read a mark that you can see (for example which colour a ring blocks). It never creates a mark.
- A rune in fog or under a question mark hides its type. Do not guess the type there.
- Say how sure you are in "confidence": the chance, from 0 to 1, that the user would give exactly your type AND your states.
  Use below 0.7 when two readings fit. Do not use 1.0.
- The reason is ONE short sentence that names what you see."""

RULES = """Rune types: water, fire, wood, light, dark, heart (the six colours); unknown (only with the state hidden, or when no type can be read).
Rune states (choose every state the rune shows; "normal" means no special mark and is used alone): {states}
Handling (how a route must treat the rune): {handling}
Handling hints: a plain or enhanced rune that no hint changes is "{ordinary}". Sticky and shot runes: "do not touch". A frozen rune: "{movable}".
If the hint of a state does not decide the handling, answer "unknown".

Reply with exactly one JSON object, one of:
{{"unknown": false, "type": "<type>", "states": ["<state>", ...], "handling": "<handling>", "confidence": <0..1>, "reason": "<one sentence>"}}
{{"unknown": true, "confidence": <0..1>, "reason": "<one sentence>"}}"""


# ---------------------------------------------------------------------------------------------------- prompt
def state_lines():
    """One line per state: the name, the title and the hint (the same text as the review page and the pane form)."""
    from state_examples import STATE_HINTS, STATE_TITLES
    lines = []
    for state in q.STATES:
        if state in ('new', 'shield', 'elf_mark'):
            continue
        title = STATE_TITLES.get(state, state.replace('_', ' ').capitalize())
        lines.append(f'- {state} ({title}): {STATE_HINTS[state]}')
    return lines


def build_prompt(meta, enemy_skill='', question='', options=()):
    """The text of the question. The pictures are attached in this order: 1 the crop, 2 the board, 3 the sheet of examples."""
    col, row = meta.get('col'), meta.get('row')
    parts = [
        f'The pictures: 1. the rune in question, enlarged. 2. The whole board; the rune is the one in the red box (column {col}, row {row},'
        ' counted from 0 at the top left). 3. A sheet of examples: every rune type and every rune state with its name. Where the sheet'
        ' says "no example yet" there is no picture of that state.',
        '',
        RULES.format(states=', '.join(s for s in q.STATES if s not in ('new', 'shield', 'elf_mark')), handling=' | '.join(q.HANDLING),
                     ordinary=q.ORDINARY, movable=q.MOVABLE),
        '',
        'What each state looks like and means:',
        *state_lines(),
    ]
    if enemy_skill.strip():
        parts += ['', 'Enemy skill text of this wave (it may explain a mark that you can see; it does not create one):', enemy_skill.strip()]
    if question.strip():
        shown = ' | '.join(options)
        parts += ['', 'The user also asks this question about the rune:', question.strip(),
                  ('Allowed answers: ' + shown) if options else 'Answer in a few words.',
                  'Reply with a JSON object with the keys "unknown" (true or false), "answer" (one of the allowed answers, or "unknown"), "confidence" and "reason". The keys type, states and handling are not needed then.']
    return '\n'.join(parts)


def board_picture(frame_path, col, row, out):
    """PNG of the board (6 x 5 cells) with the cell COL,ROW in a red box."""
    import cv2
    import layout
    from rune_data import frame
    b = layout.load().board()
    top, left, cell = b['top'], b['left'], b['cell']
    im = frame(Path(frame_path), True)
    board = im[top:top + cell * 5, left:left + cell * 6].copy()
    x, y = col * cell, row * cell
    cv2.rectangle(board, (x + 3, y + 3), (x + cell - 4, y + cell - 4), (0, 0, 255), 6)
    cv2.imwrite(str(out), board)
    return out


def crop_picture(crop_path, out, scale=2):
    import cv2
    im = cv2.imread(str(crop_path))
    if im is None:
        raise ValueError(f'cannot read the crop {crop_path}')
    cv2.imwrite(str(out), cv2.resize(im, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC))
    return out


# ---------------------------------------------------------------------------------------------------- the model call
def pi_command():
    """The command that starts pi: node with pi's own cli.js (no shell quoting), else the `pi` program."""
    exe = shutil.which('pi')
    if exe:
        base = Path(exe).resolve().parent
        cli = base / 'node_modules' / '@earendil-works' / 'pi-coding-agent' / 'dist' / 'bundle' / 'cli.js'
        node = shutil.which('node')
        if cli.is_file() and node:
            return [node, str(cli)]
        return [exe]
    raise RuntimeError('pi is not on the PATH')


def call_pi(model, system_file, prompt_file, images, thinking=DEFAULT_THINKING, timeout=CALL_TIMEOUT):
    """One headless pi call. Returns dict(text, usage, seconds, model_ms). Raises RuntimeError on a failure."""
    command = [*pi_command(), '--mode', 'json', '-p', '--no-session', '--no-tools', '--no-extensions', '--no-skills',
               '--no-context-files', '--no-prompt-templates', '--no-mcp', '--thinking', thinking, '--model', model,
               '--system-prompt', str(system_file), *[f'@{p}' for p in images], f'@{prompt_file}']
    started = time.monotonic()
    try:
        done = subprocess.run(command, capture_output=True, timeout=timeout, cwd=tempfile.gettempdir(), stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired as error:
        raise RuntimeError(f'the judge call took longer than {timeout} s') from error
    seconds = time.monotonic() - started
    message = None
    for line in done.stdout.decode('utf-8', 'replace').splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if event.get('type') == 'message_end' and (event.get('message') or {}).get('role') == 'assistant':
            message = event['message']
    if message is None or message.get('stopReason') in ('error', 'aborted'):
        why = (message or {}).get('errorMessage') or done.stderr.decode('utf-8', 'replace').strip()[-300:] or f'exit {done.returncode}'
        raise RuntimeError(f'the judge call failed: {why}')
    text = ''.join(part.get('text', '') for part in message.get('content', []) if part.get('type') == 'text')
    usage = message.get('usage') or {}
    return dict(text=text, seconds=seconds, model_ms=message.get('durationMs'),
                usage=dict(input=usage.get('input', 0), output=usage.get('output', 0), cache_read=usage.get('cacheRead', 0),
                           cache_write=usage.get('cacheWrite', 0), total=usage.get('totalTokens', 0),
                           cost=(usage.get('cost') or {}).get('total', 0.0)))


# ---------------------------------------------------------------------------------------------------- the reply
class Invalid(ValueError):
    pass


def parse_reply(text, options=(), question=False):
    """The validated answer of the judge from its reply TEXT: dict(unknown, base, states, handling, confidence, reason[, answer]).
    Raises Invalid. An answer with type unknown and no hidden state is read as `unknown`. QUESTION: a free-text question was asked: the
    reply needs the key "answer" and the rune keys are not read."""
    start, end = text.find('{'), text.rfind('}')
    if start < 0 or end < start:
        raise Invalid('no JSON object in the reply')
    try:
        data = json.loads(text[start:end + 1])
    except ValueError as error:
        raise Invalid(f'the reply is not JSON: {error}') from error
    if not isinstance(data, dict):
        raise Invalid('the reply is not an object')
    confidence = data.get('confidence')
    if isinstance(confidence, bool) or not isinstance(confidence, (int, float)) or not math.isfinite(confidence) or not 0 <= confidence <= 1:
        raise Invalid('confidence must be a number from 0 to 1')
    reason = str(data.get('reason') or '').strip()[:MAX_REASON]
    out = dict(unknown=False, base=None, states=None, handling=None, confidence=float(confidence), reason=reason)
    unknown = data.get('unknown')
    if not isinstance(unknown, bool):
        raise Invalid('unknown must be true or false')
    if question:
        choice = data.get('answer')
        if not isinstance(choice, str) or not choice.strip() or len(choice) > 3000:
            raise Invalid('the reply needs a text answer')
        if options and choice != 'unknown' and choice not in options:
            raise Invalid('the answer is not one of the options')
        out['answer'] = choice
        out['unknown'] = unknown or choice == 'unknown'
        return out
    if unknown:
        out['unknown'] = True
        return out
    try:
        base, states, handling = __import__('judge_store').clean_answer(data.get('type'), data.get('states'), data.get('handling'))
    except ValueError as error:
        raise Invalid(str(error)) from error
    if base == 'unknown' and 'hidden' not in states:
        out['unknown'] = True
        return out
    out.update(base=base, states=states, handling=handling)
    return out


# ---------------------------------------------------------------------------------------------------- cache and one answer
def inputs_hash(model, crop_hash, enemy_skill='', question='', options=(), thinking=DEFAULT_THINKING):
    text = json.dumps([PROMPT_VERSION, model, crop_hash, enemy_skill.strip(), question.strip(), list(options), thinking], ensure_ascii=False)
    return sha256(text.encode('utf-8')).hexdigest()


def cache_file(cache, model, crop_hash, h):
    return Path(cache) / re.sub(r'[^A-Za-z0-9._-]+', '_', model) / f'{crop_hash[:16]}-{h[:16]}.json'


def cache_read(path):
    try:
        data = json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) and data.get('prompt_version') == PROMPT_VERSION else None


def cache_write(path, entry):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(entry, ensure_ascii=False, indent=1, sort_keys=True), encoding='utf-8')
    os.replace(tmp, path)


def default_cache(review):
    return Path(review) / 'judge-cache'


def judge_crop(meta, crop_file, frame_file, model, *, review, cache=None, runner=None, enemy_skill='', question='', options=(),
               thinking=DEFAULT_THINKING, exclude=None, retry_invalid=False, sheet_file=None):
    """Ask MODEL about one rune. META: the review item (col, row, crop_hash). Returns dict(status, answer, usage, seconds, cached, raw ...)
    with status 'answer', 'unknown', 'invalid' or 'error'. An error is never cached. RUNNER(model, system_file, prompt_file, images, thinking)
    replaces the pi call (tests, a fake judge). EXCLUDE: pixel hashes the sheet must not show (default: this crop)."""
    crop_hash = meta['crop_hash']
    h = inputs_hash(model, crop_hash, enemy_skill, question, options, thinking)
    path = cache_file(cache if cache is not None else default_cache(review), model, crop_hash, h)
    hit = cache_read(path)
    if hit is not None and not (retry_invalid and hit.get('status') == 'invalid'):
        return dict(hit, cached=True)
    runner = runner or (lambda m, s, p, i, t: call_pi(m, s, p, i, t))
    with tempfile.TemporaryDirectory(prefix='tos-judge-') as folder:
        folder = Path(folder)
        images = [crop_picture(crop_file, folder / '1-crop.png'), board_picture(frame_file, meta['col'], meta['row'], folder / '2-board.png')]
        if sheet_file:
            shutil.copyfile(sheet_file, folder / '3-sheet.png')
        else:
            import state_examples
            state_examples.live_sheet(folder / '3-sheet.png', review, folder / 'examples',
                                      exclude={crop_hash} if exclude is None else exclude)
        images.append(folder / '3-sheet.png')
        (folder / 'system.md').write_text(SYSTEM, encoding='utf-8')
        (folder / 'prompt.md').write_text(build_prompt(meta, enemy_skill, question, options), encoding='utf-8')
        try:
            reply = runner(model, folder / 'system.md', folder / 'prompt.md', images, thinking)
        except Exception as error:   # never cached: the next run asks again
            return dict(status='error', error=f'{type(error).__name__}: {error}', model=model, crop_hash=crop_hash, cached=False)
    entry = dict(prompt_version=PROMPT_VERSION, model=model, crop_hash=crop_hash, thinking=thinking, time=datetime.now(timezone.utc).isoformat(),
                 raw=reply['text'], usage=reply.get('usage') or {}, seconds=reply.get('seconds'), model_ms=reply.get('model_ms'))
    try:
        answer = parse_reply(reply['text'], options, bool(question.strip()))
        entry.update(status='unknown' if answer['unknown'] else 'answer', answer=answer)
    except Invalid as error:
        entry.update(status='invalid', error=str(error), answer=None)
    cache_write(path, entry)
    return dict(entry, cached=False)


def judge_key(review, key, model, **kwargs):
    """Ask MODEL about the review item KEY (a rune question). The enemy skill, the cache and the runner come as keyword arguments."""
    meta = q.item(review, key)
    if meta['kind'] != 'cells':
        raise ValueError('the judge reads runes only')
    return judge_crop(meta, Path(review) / 'items' / key / 'crop.png', meta['files']['pre'], model, review=review, **kwargs)


def store_provisional(review, key, result, enemy_skill=''):
    """Store the answer of judge_key as a PROVISIONAL answer (judge_store.py). Returns the record, or None for unknown / invalid / error.
    Raises judge_store.StoreError when the user settled the item (answered it, or called the judge answer wrong): the cache never brings it back."""
    import judge_store
    if result.get('status') != 'answer':
        return None
    record = judge_store.make_record(key, result['model'], result['answer'], enemy_skill=enemy_skill)
    judge_store.put(review, record)
    return record


def provisional_answer(review, key, model=None, serial=None, **kwargs):
    """Ask the judge about the queued rune item KEY and store a PROVISIONAL answer. -> dict(status, key, model, ...):
    'provisional' (stored; answer, policy = what it may open on this device), 'unknown' (the judge refused: nothing stored), 'invalid' or
    'error' (no usable reply: nothing stored). Only a plain rune question is judged: a decision or a card is the user's (stricter)."""
    model = model or DEFAULT_MODEL
    meta = q.item(review, key)
    if meta['kind'] != 'cells' or q.QuestionIndex(review).prompt(key, meta):
        return dict(status='skipped', key=key, model=model, reason='only a plain rune question is judged; a decision or a card name is for the user')
    import judge_store
    old = judge_store.load(review).get(key)
    if judge_store.user_row(review, key) is not None or (old and old['status'] in ('wrong', 'confirmed')):
        # the user's verdict is final: no model call, nothing stored, and the cache cannot bring a rejected answer back
        return dict(status='rejected', key=key, model=model, reason='the user answered this item or called the judge answer wrong; it is for the user')
    why = judge_store.pixel_block(review, key)
    if why:   # work order 79 (review 76 round 2, M1): the user's answer for the same pixels covers them; no model call
        return dict(status='rejected', key=key, model=model, reason=why)
    result = judge_key(review, key, model, **kwargs)
    out = dict(status=result['status'], key=key, model=model, cached=result.get('cached', False), usage=result.get('usage'), seconds=result.get('seconds'))
    if result['status'] in ('error', 'invalid'):
        out['reason'] = result.get('error')
    elif result['status'] == 'unknown':
        out['reason'] = result['answer']['reason']
        out['confidence'] = result['answer']['confidence']
    else:
        try:
            record = store_provisional(review, key, result, kwargs.get('enemy_skill', ''))
        except judge_store.StoreError as error:
            return dict(out, status='rejected', reason=str(error))
        a = result['answer']
        out.update(status='provisional', answer=dict(base=record['base'], states=record['states'], handling=record['handling'],
                                                     confidence=record['confidence'], reason=record['reason']), who=record['who'],
                   policy=verdict(review, key, record, serial), enemy_skill=record.get('enemy_skill', ''))
    return out


def verdict(review, key, record, serial=None):
    """The policy verdict for a provisional RECORD on the device that gets the input (SERIAL, else TOS_SERIAL): dict(device_class, counts, reason)."""
    import judge_policy
    import judge_store
    policy, klass, error = judge_policy.effective(serial=serial)
    if policy is None:
        return dict(device_class=klass, counts=False, reason=error)
    ok, why = judge_store.decide(review, record, policy, klass)
    return dict(device_class=klass, counts=ok, reason=why)


# ---------------------------------------------------------------------------------------------------- the benchmark
def truth_states(state):
    """(states, notes): the user's state text read in the vocabulary of the judge. Free-text notes the user typed instead of a name
    ('sticky. when drag touched ...', 'same as sticky') read as sticky; the notes list says so."""
    out, notes = [], []
    for name in q.canonical_states(q.state_names(state)):
        if name not in q.STATES:
            low = name.lower()
            if low.startswith('sticky') or low.startswith('same as sticky'):
                notes.append(f'state text {name[:40]!r} read as sticky')
                name = 'sticky'
            else:
                name = 'other:' + name[:40]
        if name not in out:
            out.append(name)
    return [s for s in out if s != 'normal'] or ['normal'], notes


def benchmark_items(review, skip_report=None):
    """[dict(key, base, states, handling, crop, frame, col, row, meta)]: the user's own rune answers that can be judged. Skipped, with the
    reason in SKIP_REPORT: held answers (learn-hold.json), quarantined rows (labels-quarantine.csv), a source frame that is missing or
    changed, a crop that does not match, a free-text question, an answer that is not a complete rune answer."""
    import known_states
    review = Path(review)
    quarantined = set()
    qpath = review / 'labels-quarantine.csv'
    if qpath.is_file():
        with qpath.open(encoding='utf-8-sig', newline='') as f:
            quarantined = {row[0] for row in csv.reader(f) if row}
    questions = q.QuestionIndex(review)
    out = []

    def skip(key, why):
        if skip_report is not None:
            skip_report.append((key, why))
    for key, row in q.sheet(review).items():
        if key in quarantined:
            skip(key, 'quarantined'); continue
        if row.get('who') != 'user' or row.get('source') != 'user' or row.get('answer') or not row.get('label'):
            continue
        try:
            meta = q.item(review, key)
        except (OSError, ValueError) as error:
            skip(key, f'item unreadable: {error}'); continue
        if meta['kind'] != 'cells' or not questions.recognition(key, meta):
            continue
        if known_states.is_held(row):
            skip(key, 'held (learn-hold.json, or a new state name that cannot train)'); continue
        base, state, handling = (row.get(k) or '' for k in ('base', 'state', 'handling'))
        if base not in q.BASES or handling not in q.HANDLING or not state:
            skip(key, 'not a complete rune answer'); continue
        frame = Path(meta['files']['pre'])
        crop = review / 'items' / key / 'crop.png'
        try:
            if sha256(frame.read_bytes()).hexdigest() != meta['frame']:
                skip(key, 'source frame changed'); continue
            if known_states.crop_hash(crop.read_bytes()) != meta['crop_hash']:
                skip(key, 'crop changed'); continue
        except (OSError, ValueError) as error:
            skip(key, f'source missing: {error}'); continue
        states, notes = truth_states(state)
        out.append(dict(key=key, base=base, states=states, handling=handling, crop=str(crop), frame=str(frame), col=meta['col'], row=meta['row'],
                        meta=meta, notes=notes, time=row.get('time')))
    return sorted(out, key=lambda x: (x['time'] or '', x['key']))


def score(item, result):
    """dict(answered, type_ok, state_ok, both_ok, handling_ok, confidence) for one benchmark row. An unknown, invalid or failed call is not answered."""
    answer = result.get('answer') if result.get('status') == 'answer' else None
    if not answer:
        return dict(answered=False, type_ok=False, state_ok=False, both_ok=False, handling_ok=False, confidence=(result.get('answer') or {}).get('confidence'))
    type_ok = answer['base'] == item['base']
    state_ok = set(answer['states']) == set(item['states'])
    return dict(answered=True, type_ok=type_ok, state_ok=state_ok, both_ok=type_ok and state_ok, handling_ok=answer['handling'] == item['handling'],
                confidence=answer['confidence'])


THRESHOLDS = (0.5, 0.6, 0.7, 0.8, 0.85, 0.9, 0.95, 0.98)
WRONG_AT = 0.8


def summarise(rows, threshold_grid=THRESHOLDS, wrong_at=WRONG_AT):
    """The numbers of one model. ROWS: dicts item, result, score."""
    n = len(rows)
    answered = [r for r in rows if r['score']['answered']]
    # Two rows with the same pixels share one call (the cache): count its tokens, cost and time once.
    first, seen = [], set()
    for r in rows:
        if r['item']['meta']['crop_hash'] not in seen and r['result'].get('status') in ('answer', 'unknown', 'invalid'):
            seen.add(r['item']['meta']['crop_hash'])
            first.append(r)
    usage = [r['result'].get('usage') or {} for r in first]
    def rate(k): return None if not n else round(k / n, 4)
    by_state = {}
    for r in rows:
        for state in r['item']['states']:
            d = by_state.setdefault(state, dict(n=0, answered=0, type_ok=0, state_ok=0, both_ok=0, unknown=0))
            d['n'] += 1
            d['answered'] += r['score']['answered']
            d['unknown'] += r['result'].get('status') == 'unknown'
            for k in ('type_ok', 'state_ok', 'both_ok'):
                d[k] += r['score'][k]
    wrong = [r for r in answered if not r['score']['both_ok'] and r['score']['confidence'] >= wrong_at]
    grid = []
    for t in threshold_grid:
        above = [r for r in answered if r['score']['confidence'] >= t]
        grid.append(dict(threshold=t, answered=len(above), correct=sum(r['score']['both_ok'] for r in above),
                         wrong=sum(not r['score']['both_ok'] for r in above)))
    seconds = [r['result'].get('seconds') for r in first if r['result'].get('seconds')]
    model_ms = [r['result'].get('model_ms') for r in first if r['result'].get('model_ms')]
    return dict(n=n, answered=len(answered), unknown=sum(r['result'].get('status') == 'unknown' for r in rows),
                invalid=sum(r['result'].get('status') == 'invalid' for r in rows), errors=sum(r['result'].get('status') == 'error' for r in rows),
                type_ok=sum(r['score']['type_ok'] for r in rows), state_ok=sum(r['score']['state_ok'] for r in rows),
                both_ok=sum(r['score']['both_ok'] for r in rows), handling_ok=sum(r['score']['handling_ok'] for r in rows),
                rates=dict(type=rate(sum(r['score']['type_ok'] for r in rows)), state=rate(sum(r['score']['state_ok'] for r in rows)),
                           both=rate(sum(r['score']['both_ok'] for r in rows))),
                by_state=by_state, thresholds=grid,
                confidently_wrong=[dict(key=r['item']['key'], crop=r['item']['crop'], truth=f"{r['item']['base']}:{';'.join(r['item']['states'])}",
                                        judge=f"{r['result']['answer']['base']}:{';'.join(r['result']['answer']['states'])}",
                                        confidence=r['score']['confidence'], reason=r['result']['answer']['reason']) for r in wrong],
                tokens=dict(input=sum(u.get('input', 0) for u in usage), output=sum(u.get('output', 0) for u in usage),
                            cache_read=sum(u.get('cache_read', 0) for u in usage), cache_write=sum(u.get('cache_write', 0) for u in usage)),
                cost=round(sum(u.get('cost', 0) for u in usage), 4),
                seconds_per_answer=round(sum(seconds) / len(seconds), 1) if seconds else None,
                model_seconds_per_answer=round(sum(model_ms) / len(model_ms) / 1000, 1) if model_ms else None)


def run_benchmark(review, models, *, cache, runner=None, workers=3, limit=None, thinking=DEFAULT_THINKING, log=print):
    """Run every model over every judgeable user answer. Returns ({model: [rows]}, skip report). Cached answers cost nothing."""
    skipped = []
    items = benchmark_items(review, skipped)
    if limit:
        items = items[:limit]
    result = {}
    for model in models:
        done = []

        def one(item):
            r = judge_crop(item['meta'], item['crop'], item['frame'], model, review=review, cache=cache, runner=runner, thinking=thinking)
            return dict(item=item, result=r, score=score(item, r))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for n, row in enumerate(pool.map(one, items), 1):
                done.append(row)
                log(f'{model} {n}/{len(items)} {row["item"]["key"][:10]} truth {row["item"]["base"]}:{";".join(row["item"]["states"])} -> '
                    f'{row["result"].get("status")}{"(cached)" if row["result"].get("cached") else ""}'
                    + (f' {row["result"]["answer"]["base"]}:{";".join(row["result"]["answer"]["states"])} {row["result"]["answer"]["confidence"]:.2f}' if row['result'].get('status') == 'answer' else ''))
        result[model] = done
    return result, skipped


def save_results(out, results, skipped):
    """Write results-<model>.json (every row: truth, answer, usage) and skipped.json under OUT. No pictures, no private paths beyond the crop file."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    for model, rows in results.items():
        data = dict(prompt_version=PROMPT_VERSION, model=model, summary=summarise(rows), rows=[
            dict(key=r['item']['key'], crop=r['item']['crop'], truth=dict(base=r['item']['base'], states=r['item']['states'], handling=r['item']['handling'],
                                                                         notes=r['item']['notes']),
                 status=r['result'].get('status'), answer=r['result'].get('answer'), error=r['result'].get('error'),
                 usage=r['result'].get('usage'), seconds=r['result'].get('seconds'), model_ms=r['result'].get('model_ms'), cached=r['result'].get('cached'),
                 score=r['score']) for r in rows])
        (out / ('results-' + re.sub(r'[^A-Za-z0-9._-]+', '_', model) + '.json')).write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding='utf-8')
    (out / 'skipped.json').write_text(json.dumps(skipped, ensure_ascii=False, indent=1), encoding='utf-8')


def load_results(out):
    """{model: data} of the saved results-*.json files under OUT."""
    found = {}
    for path in sorted(Path(out).glob('results-*.json')):
        data = json.loads(path.read_text(encoding='utf-8'))
        found[data['model']] = data
    return found


def recommend(summaries, min_state_n=10):
    """The advice from the numbers: per model the lowest threshold with no wrong answer at or above it (None when there is none),
    the number of answers it keeps, and the states that are safe (at least MIN_STATE_N rows, no wrong answer at that threshold)."""
    out = {}
    for model, s in summaries.items():
        safe = None
        for g in s['thresholds']:
            if g['answered'] and g['wrong'] == 0:
                safe = g
                break
        out[model] = dict(threshold=safe['threshold'] if safe else None, kept=safe['answered'] if safe else 0, of=s['n'])
    return out


def markdown(results, skipped):
    """The benchmark report (markdown) from loaded results (load_results)."""
    summaries = {m: d['summary'] for m, d in results.items()}
    lines = ['# Judge benchmark (work order 76)', '',
             'Ground truth: the user\'s own rune answers (labels.csv, who user). Each answer is judged from its crop, the board, the sheet of '
             'examples (leave-one-out: the sheet never shows the judged crop) and the state hints, without the user\'s answer.', '',
             f'Rows judged per model: {max((s["n"] for s in summaries.values()), default=0)}. Skipped: {len(skipped)} ' +
             ('(' + '; '.join(f'{k[:10]} {why}' for k, why in skipped) + ')' if skipped else '') + '.', '',
             '| model | n | type | state | both | unknown | invalid | errors | handling (info) | cost | s per answer (wall / model) | tokens in / out |', '|---|---|---|---|---|---|---|---|---|---|---|---|']
    for m, s in summaries.items():
        n = s['n']
        pct = lambda k: f'{k}/{n} = {100 * k / n:.0f}%' if n else '-'
        lines.append(f'| {m} | {n} | {pct(s["type_ok"])} | {pct(s["state_ok"])} | {pct(s["both_ok"])} | {s["unknown"]} | {s["invalid"]} | {s["errors"]} | '
                     f'{pct(s["handling_ok"])} | ${s["cost"]:.2f} | {s["seconds_per_answer"]} / {s["model_seconds_per_answer"]} | '
                     f'{s["tokens"]["input"] + s["tokens"]["cache_read"] + s["tokens"]["cache_write"]} / {s["tokens"]["output"]} |')
    lines += ['', 'The columns type, state and both count a row as right only when the judge answered and agreed with the user. `unknown` is a refusal: it is not an error.', '']
    for m, s in summaries.items():
        lines += [f'## {m}', '', '### By state of the user\'s answer (a multi-state answer counts in each of its states)', '',
                  '| state | n | answered | unknown | type | state | both |', '|---|---|---|---|---|---|---|']
        for state, d in sorted(s['by_state'].items(), key=lambda kv: -kv[1]['n']):
            lines.append(f'| {state} | {d["n"]} | {d["answered"]} | {d["unknown"]} | {d["type_ok"]} | {d["state_ok"]} | {d["both_ok"]} |')
        lines += ['', '### Confidence threshold (answers at or above it: how many, how many exactly right, how many wrong)', '',
                  '| threshold | answered | right | wrong |', '|---|---|---|---|']
        for g in s['thresholds']:
            lines.append(f'| {g["threshold"]:.2f} | {g["answered"]} | {g["correct"]} | {g["wrong"]} |')
        lines += ['', f'### Confidently WRONG (confidence {WRONG_AT:.2f} or more): {len(s["confidently_wrong"])}', '']
        for w in s['confidently_wrong']:
            lines.append(f'- {w["confidence"]:.2f} truth `{w["truth"]}` judge `{w["judge"]}`: {w["reason"]} ({w["crop"]})')
        lines.append('')
    advice = recommend(summaries)
    lines += ['## Numbers behind the recommendation', '']
    for m, a in advice.items():
        lines.append(f'- {m}: lowest threshold with no wrong answer at or above it: {a["threshold"]}; it keeps {a["kept"]} of {a["of"]} rows.')
    return '\n'.join(lines) + '\n'


# ---------------------------------------------------------------------------------------------------- command line
def _cell(text):
    if not re.fullmatch(r'[0-5],[0-4]', text or ''):
        raise ValueError('Use COL,ROW (col 0-5, row 0-4).')
    return tuple(map(int, text.split(',')))


def main(argv=None, out=None, runner=None):
    out = out or sys.stdout
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='cmd', required=True)
    a_ = sub.add_parser('ask', help='ask the judge about one rune of a saved frame')
    a_.add_argument('--frame', type=Path, required=True)
    a_.add_argument('--cell', required=True, metavar='COL,ROW')
    a_.add_argument('--question')
    a_.add_argument('--options', nargs='*', default=[])
    a_.add_argument('--enemy-skill', default='')
    a_.add_argument('--enemy-skill-file', type=Path)
    a_.add_argument('--store', action='store_true', help='queue the question and store the answer as a PROVISIONAL answer (never with --question)')
    b_ = sub.add_parser('benchmark', help='run models over the user\'s own answers')
    b_.add_argument('--models', nargs='+', required=True, metavar='MODEL')
    b_.add_argument('--limit', type=int)
    b_.add_argument('--workers', type=int, default=3)
    b_.add_argument('--out', type=Path, default=FIXTURES)
    b_.add_argument('--dry-run', action='store_true', help='list the rows and the cache state; call no model')
    r_ = sub.add_parser('report', help='write the report from saved results')
    r_.add_argument('--out', type=Path, default=FIXTURES)
    r_.add_argument('--report', type=Path)
    for sp in (a_, b_, sub.add_parser('pending'), sub.add_parser('flagged'), sub.add_parser('policy')):
        sp.add_argument('--review', type=Path, default=q.REVIEW)
    for sp in (a_, b_):
        sp.add_argument('--cache', type=Path, help='answer cache (default: <review>/judge-cache)')
        sp.add_argument('--thinking', default=DEFAULT_THINKING, choices=('off', 'minimal', 'low', 'medium', 'high'))
    a_.add_argument('--model', default=DEFAULT_MODEL)
    a = p.parse_args(argv)
    try:
        if a.cmd == 'ask':
            col, row = _cell(a.cell)
            skill = a.enemy_skill_file.read_text(encoding='utf-8') if a.enemy_skill_file else a.enemy_skill
            if a.question and a.store:
                raise ValueError('A free-text question is advisory only: it is not stored as a provisional answer.')
            if a.store:
                import pane_answer
                prepared = pane_answer.prepare(a.frame, f'{col},{row}', None, a.review)
                key = prepared['key']
                result = judge_key(a.review, key, a.model, cache=a.cache, runner=runner, enemy_skill=skill, thinking=a.thinking)
                record = store_provisional(a.review, key, result, skill)
                print(json.dumps(dict(key=key, result=result, stored=bool(record), policy=verdict(a.review, key, record) if record else None),
                                 ensure_ascii=False), file=out)
                return 0 if result['status'] != 'error' else 1
            # without --store nothing is written to the review folder: the crop is cut from the frame
            import cv2
            from rune_data import cells, frame
            im = frame(a.frame, True)
            crop = list(cells(im))[6 * row + col]
            with tempfile.TemporaryDirectory(prefix='tos-judge-ask-') as folder:
                crop_file = Path(folder) / 'crop.png'
                cv2.imwrite(str(crop_file), crop)
                meta = dict(col=col, row=row, crop_hash=sha256(crop.tobytes()).hexdigest(), kind='cells')
                result = judge_crop(meta, crop_file, a.frame, a.model, review=a.review, cache=a.cache, runner=runner, enemy_skill=skill,
                                    question=a.question or '', options=a.options, thinking=a.thinking)
            print(json.dumps(result, ensure_ascii=False), file=out)
            return 0 if result['status'] != 'error' else 1
        if a.cmd == 'benchmark':
            cache = a.cache or (a.out / 'cache')
            if a.dry_run:
                skipped = []
                items = benchmark_items(a.review, skipped)
                items = items[:a.limit] if a.limit else items
                print(json.dumps(dict(rows=len(items), skipped=skipped, models=a.models, cache=str(cache)), ensure_ascii=False), file=out)
                return 0
            results, skipped = run_benchmark(a.review, a.models, cache=cache, runner=runner, workers=a.workers, limit=a.limit, thinking=a.thinking,
                                             log=lambda t: print(t, file=sys.stderr, flush=True))
            save_results(a.out, results, skipped)
            for model, rows in results.items():
                s = summarise(rows)
                print(f'{model}: both right {s["both_ok"]}/{s["n"]}, unknown {s["unknown"]}, tokens in {s["tokens"]["input"] + s["tokens"]["cache_read"] + s["tokens"]["cache_write"]}'
                      f' out {s["tokens"]["output"]}, cost ${s["cost"]:.2f}', file=sys.stderr)
            print(markdown(load_results(a.out), skipped), file=out)
            return 0
        if a.cmd == 'report':
            skipped = json.loads((a.out / 'skipped.json').read_text(encoding='utf-8')) if (a.out / 'skipped.json').is_file() else []
            text = markdown(load_results(a.out), [tuple(x) for x in skipped])
            if a.report:
                a.report.write_text(text, encoding='utf-8')
            print(text, file=out)
            return 0
        import judge_store
        if a.cmd == 'pending':
            print(json.dumps([judge_store.describe(a.review, r) for r in judge_store.pending(a.review)], ensure_ascii=False, indent=1), file=out)
            return 0
        if a.cmd == 'flagged':
            print(json.dumps(judge_store.flagged(a.review), ensure_ascii=False, indent=1), file=out)
            return 0
        import judge_policy
        return judge_policy.main([])
    except (ValueError, OSError, RuntimeError) as error:
        print(json.dumps(dict(status='error', error=str(error)), ensure_ascii=False), file=out)
        return 1


if __name__ == '__main__':
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8')
    sys.exit(main())
