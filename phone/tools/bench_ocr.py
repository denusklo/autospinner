"""Measure screen.py on labeled, local captures. No device or network access."""
import os
import argparse
from collections import Counter
import functools
import hashlib
import json
from pathlib import Path
import statistics
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
ARCHIVE = Path(os.environ.get('TOS_SHOTS') or ROOT / 'phone/screenshots')
sys.path.insert(0, str(ROOT / '.agents/skills/tos-phone-tour/scripts'))
import screen
from ocr import normalize

S = 'stones-run-20261203-214304'
P = 'pandora-20261204-002729'
A = 'arena-run-20261203-193524'
A1 = 'arena-run-20261203-184447'
A2 = 'arena-run-20261203-190053'
D = 'dismantle8-20261202-233513'
D8 = 'dismantle8b-20261203-000956'
D5 = 'dismantle-souls-20261203-142654'
T = 'stamina2-20261203-230904'
DROP = 'drops-20261204-0128'
CASES = []
# Account data (stamina, Magic Stones, coins) is NOT written in this tracked file (privacy, issue #62, work order 100). A label with the value
# PRIVATE takes its value from the local file ARCHIVE/bench-private-truth.json ({"<image path>": {"coins": N, ...}}, never committed). Without
# that file the label is dropped: the field is not scored, every other label still is.
PRIVATE = object()
PRIVATE_FIELDS = ('stamina', 'magic_stones', 'coins')
NOT_SCORED = []   # (image, field) of every private label that has no value in the local file


@functools.lru_cache(maxsize=None)
def private_truth():
    path = ARCHIVE / 'bench-private-truth.json'
    return json.loads(path.read_text(encoding='utf-8')) if path.is_file() else {}


def case(folder, stem, category, source='actions.log', **truth):
    # The source is adjacent to the PNG unless it names a path from the archive root.
    source = f'{folder}/{source}' if '/' not in source else source
    image = f'{folder}/{stem}.png'
    known = private_truth().get(image, {})
    NOT_SCORED.extend((image, k) for k, v in truth.items() if v is PRIVATE and known.get(k) is None)
    truth = {k: (known.get(k) if v is PRIVATE else v) for k, v in truth.items()}
    truth = {k: v for k, v in truth.items() if v is not None}
    CASES.append((image, category, source, truth))


case(S, '01-before', 'city', stamina=PRIVATE, magic_stones=PRIVATE, coins=PRIVATE)
case(S, 'final', 'city', 'arena-task/STONES-REPORT.md', stamina=PRIVATE, magic_stones=PRIVATE, coins=PRIVATE)
case(P+'/end', 'final', 'city', 'arena-task/STAMINA-2-REPORT.md', stamina=PRIVATE, magic_stones=PRIVATE, coins=PRIVATE)
case(DROP, '00-city', 'stage list', 'arena-task/DROPS-REPORT.md', stamina=PRIVATE, regen_timer='06:05')
case(DROP, '03-stamina', 'city', 'arena-task/DROPS-REPORT.md', stamina=PRIVATE, regen_timer='03:49')
case(S+'/world1', 'back-before', 'stage list', stamina=PRIVATE, magic_stones=PRIVATE)
case(S+'/relic', 'home-before', 'stage list', stamina=PRIVATE, magic_stones=PRIVATE, coins=PRIVATE)
case(P+'/r1', 'prep-before', 'stage list')  # Earlier stamina reading, not a label for this capture.
for f in ['love', 'world1', 'world2']:
    case(S+'/'+f, 'enter-before', 'prep', magic_stones=PRIVATE, buttons=['確定'])
case(A1, '01-before', 'arena lobby', arena_tickets='5/5', magic_stones=PRIVATE, title='競技場大廳')
case(A2, '02-before', 'arena lobby', arena_tickets='4/5', magic_stones=PRIVATE)
case(A, '02-before', 'arena lobby', arena_tickets='3/5', title='競技場大廳')
case(A+'/b5', 'list-before', 'arena lobby', arena_tickets='1/5')  # No purchase was made. Other warning text is unknown.
case(A1, '05-before', 'prep', title='戰鬥準備', arena_tickets='5/5')
case(A1, '08-before', 'prep', arena_tickets='5/5', warnings={'購買': False}, buttons=['確定'])
for battle, tickets in [('b3',3), ('b4',2), ('b5',1)]:
    case(A+'/'+battle, 'enter-before', 'prep', arena_tickets=f'{tickets}/5', magic_stones=PRIVATE, buttons=['確定'], warnings={'購買': False})
    case(A+'/'+battle, 'end-01-result-before', 'result', arena_tickets=f'{tickets-1}/5', magic_stones=PRIVATE, buttons=['返回選單'])
case(A, '01-before', 'result', arena_tickets='3/5', magic_stones=PRIVATE, buttons=['返回選單'])
for f, kw in [('love',dict(magic_stones=PRIVATE,coins=PRIVATE)), ('world1',dict(magic_stones=PRIVATE)), ('world2',dict(magic_stones=PRIVATE,coins=PRIVATE))]:
    case(S+'/'+f, 'leave-before', 'drop receipt', buttons=['返回選單'], **kw)
case(P, 'leave-before', 'drop receipt', magic_stones=PRIVATE, coins=PRIVATE, buttons=['返回選單'])
case(P+'/r1', 'exit-2-leave-before', 'drop receipt', buttons=['返回選單'])
case(P+'/r2', 'settled-2-leave-before', 'drop receipt', buttons=['返回選單'])
case(P+'/r3', 'start-2-enter-inspect', 'dialog', 'arena-task/DROPS-REPORT.md', backpack='907/905', warnings={'背包上限已滿': True})
case('tour-20261130-193329', '006-after', 'transfer', backpack='911/905', title='移至素材背包')
case(D8, '004-after', 'dialog', 'skill-task-20261203/REPORT.md', warnings={'稀有/潛力': True}, buttons=['確定','取消'])
case(D5, '003-after', 'dialog', 'skill-task-20261203/REPORT.md', warnings={'稀有/潛力': False}, buttons=['確定','取消'])
case(P, 'activate-before', 'dialog', warnings={'魔法石': False}, buttons=['確定'])
case(P, 'stone-before', 'reward notice', warnings={'魔法石': True})
case(S+'/world1', 'finish-before', 'reward notice', warnings={'魔法石': True})
case(S+'/world2', 'finish-before', 'reward notice', warnings={'魔法石': True})
case(S+'/bars', 'high-before', 'task board', buttons=['中階','高階'])
case(S+'/bars', 'close-before', 'task board', buttons=['高階'])
case(D, '002-after', 'card detail', card_name_fragment='科雷')
# The old log identifies the slots, not the full names. Time these images but do not invent labels.
for slot in [111,114,117,119]:
    case(D, f'det-{slot}', 'card detail')


def warning_checks(got, labels):
    if got is None:
        return dict.fromkeys(labels, None)  # An unreadable frame is not a warning or a negative.
    lines = [normalize(t) for t in got]
    # The dismantle report describes one rare/potential warning, not two independent negatives.
    return {k: any(normalize(word) in line for word in k.split('/') for line in lines) == present
            for k, present in labels.items()}


def matches(field, got, want):
    if field == 'warnings':
        return all(warning_checks(got, want).values())
    if field == 'buttons':
        return set(want).issubset(got)
    if field == 'card_name_fragment':
        return normalize(want) in normalize(got or '')
    return normalize(got or '') == normalize(want) if field == 'title' else got == want


def score_record(path, category, source, truth, result, elapsed):
    """Export labels and their scores, never text from the OCR reader."""
    checks = {k: matches(k, result['card_name' if k == 'card_name_fragment' else k], v)
              for k, v in truth.items()}
    return dict(image=path, category=category, source=source, seconds=round(elapsed, 3), expected=truth,
                correct=checks, warning_checks=warning_checks(result['warnings'], truth.get('warnings', {})))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out', type=Path, required=True, help='Markdown report. Per-screen evidence uses the same stem and .json.')
    args = p.parse_args()
    seen = set()
    for path, _, source, _ in CASES:
        assert (ARCHIVE/source).is_file(), source
        digest = hashlib.sha256((ARCHIVE/path).read_bytes()).digest()
        assert digest not in seen, path
        seen.add(digest)
    assert len(seen) >= 40
    start = time.perf_counter()
    reader = screen.engine()
    init = time.perf_counter()-start
    evidence, hits, totals = [], Counter(), Counter()
    negatives, false = Counter(), Counter()
    for path, category, source, truth in CASES:
        start = time.perf_counter()
        result = screen.inspect(screen.read_frame(ARCHIVE/path), reader)
        elapsed = time.perf_counter()-start
        record = score_record(path, category, source, truth, result, elapsed)
        checks = record['correct']
        totals.update(checks.keys())
        hits.update(k for k,v in checks.items() if v)
        for term, present in truth.get('warnings', {}).items():
            if not present:
                negatives[term] += 1
                false[term] += record['warning_checks'][term] is False
        evidence.append(record)
    detail = args.out.with_suffix('.json')
    detail.write_text(json.dumps(evidence, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    times = [e['seconds'] for e in evidence]
    lines = ['# Screen OCR benchmark', '', f'{len(seen)} distinct archived PNGs. No phone access. One OCR engine, initialization {init:.2f} s.',
             'Labels come from the cited action logs and reports, not OCR output. Unrecorded fields do not enter the scores.',
             'Fractions count exact values, including missed reads as errors. Titles use normalized Chinese.',
             'Buttons require every listed label. A warning score covers only the categories labeled on that image. The card log gives only a name fragment.', '',
             '| Field | Correct / labeled screens | Accuracy |', '|---|---:|---:|']
    lines += [f'| {k} | {hits[k]}/{n} | {100*hits[k]/n:.1f}% |' for k,n in sorted(totals.items())]
    lines += ['', 'False warnings / labeled negatives by category: ' + ', '.join(f'{k}: {false[k]}/{v}' for k,v in negatives.items()) + '.',
              'These are category-image pairs, not warning-free screens. Unknown categories are not in a denominator.',
              f'Time per screen (decode, OCR, parse): median {statistics.median(times):.2f} s, mean {statistics.mean(times):.2f} s, range {min(times):.2f} to {max(times):.2f} s.',
              'No live capture or process startup time is included. The benchmark does not measure tap safety.',
              'An earlier stamina observation predates r1/prep-before.png. That frame contributes timing but no stamina label.',
              'A Magic Stone mention on a reward or task screen is a literal match, not necessarily a purchase prompt.',
              'Do not infer a full title or card name from a partial match.',
              f'Per-image time, labels, scores and sources: [{detail.name}]({detail.name}). No recognized text is exported.',
              'Missing text does not establish that a warning is absent. Do not use an OCR match to authorize a tap.']
    if NOT_SCORED:
        lines.insert(2, f'PRIVATE LABELS NOT SCORED: {len(NOT_SCORED)} (bench-private-truth.json missing or without these frames)')
    args.out.write_text('\n'.join(lines)+'\n', encoding='utf-8')
    print('\n'.join(lines))


if __name__ == '__main__':
    main()
