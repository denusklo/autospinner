"""Record one inspected backpack slot. Only the explicit capture command opens ADB."""
import argparse
import csv
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from uuid import uuid4

import cv2

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / 'phone/tools'))
import ask_user
import build_portrait_dataset as portraits
import match_portrait
from ocr import CONVERTER, normalize
import unicodedata
from build_portrait_dataset import screen

FIELDS = ('snapshot', 'scan_id', 'slot', 'status', 'name', 'level', 'skill_level', 'card_id', 'attribute',
          'race', 'rarity', 'cd', 'hp', 'attack', 'recovery', 'crop', 'grid', 'detail',
          'grid_sha256', 'detail_sha256', 'ocr_name', 'portrait_name', 'distance', 'source')
METADATA = ('level', 'skill_level', 'card_id', 'attribute', 'race', 'rarity', 'cd', 'hp', 'attack', 'recovery')
RACES = ('人類', '獸類', '妖精類', '龍類', '神族', '魔族', '機械族', '強化素材', '進化素材')


def name_key(name):
    # Ignore spacing and the common interpuncts, but retain form numbers and other symbols.
    return re.sub(r'[\s・·‧]+', '', CONVERTER.convert(unicodedata.normalize('NFKC', name))).casefold()


def known_name(name):
    return name_key(name or '') not in ('', 'unknown')


def identified(row):
    return row['status'] in ('agreed', 'answered') and known_name(row['name'])


def digest(data):
    return sha256(data).hexdigest()


def atomic(path, data, *, replace=True):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        temp = Path(f.name)
        try:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        except BaseException:
            f.close()
            temp.unlink()
            raise
    try:
        if replace:
            os.replace(temp, path)
        else:
            os.link(temp, path)  # Publish complete bytes only if the destination is absent.
    finally:
        temp.unlink(missing_ok=True)


def saved(run, name):
    return ask_user.local(run, name)


def unique(values):
    values = set(values)
    return next(iter(values)) if len(values) == 1 else ''


def reading(rows, box, pattern):
    x, y, X, Y = box
    return unique(m[1] for t, s, a, b in rows if s >= .78 and x <= a <= X and y <= b <= Y
                  if (m := re.fullmatch(pattern, t.replace(' ', ''), re.I)))


def header(reader, grid):
    rows = screen.rows(reader, grid[235:460], 0, 235)
    title = reading(rows, (130, 250, 625, 330), '(.+)')
    count = reading(rows, (840, 375, 1035, 449), r'(\d+/[1-9]\d*)')
    order = reading(rows, (748, 255, 922, 335), r'([\u3400-\u9fff]+)')
    if normalize(title) != normalize('召喚獸背包') or not count or not order:
        raise ValueError('Not the ordinary backpack with a readable count and sort order.')
    arrow = cv2.cvtColor(grid[275:324, 699:737], cv2.COLOR_BGR2GRAY) > 110
    return [count, normalize(order), digest(arrow.tobytes())]


def detail_icons(image):
    # Fixed element badge interiors from the verified No. 2372/549 and No. 578 details.
    attribute = {'afd2df026b7bd4a6c0d8d4c8d9cf5dad3cf8ab7ec850d0493ea11196c32657ee': '光',
                 'db9b6b8edb980de055693aecec76058101f693dce04a463b9eed1a0d2b1fb686': '暗'}.get(
                     digest(image[60:145, 55:150].tobytes()), '')
    strip = cv2.cvtColor(image[65:107, 250:570], cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(strip, (77, 55, 130), (106, 255, 255))
    marks = sorted(tuple(map(int, box)) for box in cv2.connectedComponentsWithStats(mask)[2][1:] if box[4] > 20)
    # Accept only the complete three- and five-mark patterns seen in archived full details.
    valid = len(marks) in (3, 5) and all(abs(x - (25 + i * 28.8)) <= 2 and 11 <= y <= 13
                                        and 18 <= w <= 21 and 22 <= h <= 25 and 210 <= area <= 300
                                        for i, (x, y, w, h, area) in enumerate(marks))
    return attribute, str(len(marks)) if valid else ''


def details(reader, image, layout):
    identity = portraits.label_detail(reader, image, layout)
    rows = screen.rows(reader, image)
    if layout == 'popup':
        skill = reading(rows, (510, 1035, 608, 1085), r'(\d{1,2})')
        race = reading(rows, (450, 1095, 608, 1165), '(.+)')
        cd = reading(rows, (185, 1055, 330, 1125), r'CD(\d{1,2})')
        stats = [(790, y - 25, 950, y + 25) for y in (990, 1060, 1130)]
    else:
        skill = reading(rows, (857, 1180, 1020, 1270), r'SLv\.?(\d{1,2})')
        race = reading(rows, (600, 1000, 805, 1080), '(.+)')
        cd = reading(rows, (700, 1180, 858, 1270), r'CD(\d{1,2})')
        stats = [(390, 915, 510, 997), (880, 915, 1035, 997), (390, 1005, 510, 1075)]
    race = unique(r for r in RACES if normalize(r) == normalize(race))
    # Read labeled text first. For a full detail, also inspect the dedicated icon regions.
    def labeled(pattern):
        return unique(m[1] for t, s, _, _ in rows if s >= .85 and (m := re.fullmatch(pattern, t.strip())))
    attr, rarity = (detail_icons(image) if layout == 'detail' else ('', ''))
    def consistent(text, icon):
        return unique(v for v in (text, icon) if v)
    return dict(ocr_name=identity['ocr_name'] or '', level=identity['ocr_lv'] or '',
                card_id=identity['ocr_no'] or '', skill_level=skill, cd=cd, race=race,
                attribute=consistent(labeled(r'屬性\s*[:：]?\s*([水火木光暗])'), attr),
                rarity=consistent(labeled(r'稀有(?:度)?\s*[:：]?\s*([1-9])\s*[★星]'), rarity),
                **dict(zip(('hp', 'attack', 'recovery'), [reading(rows, b, r'(\d+)') for b in stats])))


def load(run):
    path = run / 'progress.json'
    if not path.exists():
        return {'snapshot': run.name, 'scan_id': uuid4().hex, 'rows': {}}
    state = json.loads(path.read_bytes())
    if not re.fullmatch('[0-9a-f]{32}', state.get('scan_id', '')):
        raise ValueError('No valid scan ID in this checkpoint. Preserve it and start a new scan.')
    # Older journals could accept the review tool's 'unknown' answer as a name.
    for row in state['rows'].values():
        if row['status'] in ('answered', 'agreed') and not known_name(row['name']):
            if not row.get('question'):
                raise ValueError('Unresolved card without a saved question. Preserve this scan and start a new one.')
            row.update(status='question', name='')
    return state


def store(run, state):
    atomic(run / 'progress.json', (json.dumps(state, indent=2, ensure_ascii=False) + '\n').encode())


def record(run, slot, grid, detail, col, row, y, layout, reader, gallery):
    slot = portraits.inventory_slot(slot)
    gp, dp = saved(run, grid), saved(run, detail)
    if gp == dp or (int(slot) - 1) % 5 != col:
        raise ValueError('Wrong column for this absolute slot or identical grid and detail.')
    x, y = portraits.center(col, row, y)
    hashes = [digest(p.read_bytes()) for p in (gp, dp)]
    key = [*hashes, col, row, y, layout]
    state = load(run)
    rows = state['rows']
    old = rows.get(slot)
    if old:
        if old['key'] != key:
            raise ValueError('Slot already has different evidence. Do not replace it.')
        evidence(run, old)
        return old
    if any(r['status'] == 'question' for r in rows.values()):
        raise ValueError('Resolve the previous recognition question before the next slot.')
    # A different center inside the same physical row is not a new copy.
    if any(r['grid_sha256'] == hashes[0] and r['col'] == col and
           (r['row'] == row or abs(r['center_y'] - y) < 105) for r in rows.values()):
        raise ValueError('This grid cell already has a slot.')
    image = screen.read_frame(gp)
    crop = portraits.portrait(image, col, row, y)
    anchor = header(reader, image)
    if int(slot) > int(anchor[0].split('/')[0]) or state.setdefault('anchor', anchor) != anchor:
        raise ValueError('Backpack count, slot or sort order changed. Start a new snapshot.')
    if any(r['detail_sha256'] == hashes[1] or r['detail'] == dp.relative_to(run).as_posix() for r in rows.values()):
        raise ValueError('This detail capture already belongs to another slot.')
    # Only a recognized detail can produce a name question. A bad frame consumes no slot.
    values = details(reader, screen.read_frame(dp), layout)
    label, distance = match_portrait.nearest(match_portrait.vector(crop), gallery)
    agree = known_name(label) and name_key(label) == name_key(values['ocr_name'])
    ok, png = cv2.imencode('.png', crop)
    if not ok:
        raise ValueError('Cannot encode portrait.')
    data = png.tobytes()
    rel = f'crops/{digest(data)}.png'
    atomic(run / rel, data)
    result = dict(snapshot=state['snapshot'], slot=slot, grid=gp.relative_to(run).as_posix(),
                  detail=dp.relative_to(run).as_posix(), col=col, row=row, center_y=y, layout=layout,
                  grid_sha256=hashes[0], detail_sha256=hashes[1], crop=rel, key=key, **values,
                  portrait_name=label, distance=distance, name=label if agree else '',
                  status='agreed' if agree else 'question', source='OCR + portrait' if agree else '')
    if not agree:
        q, _ = ask_user.ask(run, [f'{col},{row}'], card=True, image=result['grid'], detail=result['detail'],
                            slot=slot, center_y=y, layout=layout, review=run / 'review')
        result['question'] = q.relative_to(run).as_posix()
    if [digest(p.read_bytes()) for p in (gp, dp)] != hashes:
        raise ValueError('Capture changed during inspection.')
    rows[slot] = result
    store(run, state)
    return result


def evidence(run, row):
    for field in ('grid', 'detail'):
        if digest(saved(run, row[field]).read_bytes()) != row[field + '_sha256']:
            raise ValueError(f'Saved {field} changed.')
    for note, checksum in row.get('review_notes', []):
        if digest(saved(run, note).read_bytes()) != checksum:
            raise ValueError('Saved answer changed.')
    data = saved(run, row['crop']).read_bytes()
    if row['crop'] != f'crops/{digest(data)}.png':
        raise ValueError('Portrait changed.')
    return data


def review(run, slot, answer, name, corrections):
    state = load(run)
    r = state['rows'][portraits.inventory_slot(slot)]
    evidence(run, r)
    p = saved(run, answer)
    raw = p.read_bytes()
    fields = {}
    for line in raw.decode('utf-8-sig').splitlines():
        if not line.strip():
            continue
        key, sep, value = line.partition('=')
        if (not sep or not value.strip() or key in fields or
                key not in ('slot', 'detail_sha256', 'name', 'source', *METADATA)):
            raise ValueError('Use one field=value record with no repeated fields.')
        fields[key] = value
    if fields.get('slot') != r['slot'] or fields.get('detail_sha256') != r['detail_sha256'] or fields.get('name') != name:
        raise ValueError('Bind the UTF-8 answer to the exact slot, detail hash and name.')
    if r['status'] == 'question' and not known_name(name):
        raise ValueError('The card remains unresolved. Supply the exact name to clear the question.')
    if name and r['status'] != 'question':
        raise ValueError('Do not replace an accepted identity.')
    required = {f'{k}={fields[k]}' for k in METADATA if k in fields}
    if set(corrections) != required or len(corrections) != len(required):
        raise ValueError('Each metadata correction needs one exact field=value line in the note.')
    for item in corrections:
        k, _, v = item.partition('=')
        valid = {'race': v in RACES, 'attribute': v in ('水', '火', '木', '光', '暗'),
                 'rarity': bool(re.fullmatch(r'[1-9]', v)),
                 'level': bool(re.fullmatch(r'(?:[1-9]\d{0,2}(?:(?:/[1-9]\d{0,2})| MAX)?|MAX)', v))}
        if not valid.get(k, bool(re.fullmatch(r'[0-9]{1,6}', v))):
            raise ValueError(f'Invalid {k}. Leave unreadable values blank.')
        r[k] = v
    if name:
        r.update(status='answered', name=name)
    ref, checksum = p.relative_to(run).as_posix(), digest(raw)
    r.setdefault('review_notes', []).append([ref, checksum])
    r['source'] += ('; ' if r['source'] else '') + ref + '#' + checksum
    store(run, state)


def progress(state):
    rows, anchor = state['rows'], state.get('anchor')
    total = int(anchor[0].split('/')[0]) if anchor else 0
    expected = set(range(1, total + 1))
    accepted = {int(k) for k, r in rows.items() if identified(r)}
    missing = sorted(expected - accepted)
    return dict(anchor=anchor, accepted=len(accepted), expected=total, next_unresolved=next(iter(missing), None),
                all_names_recorded=bool(anchor) and accepted == expected,
                metadata_incomplete=[k for k, r in rows.items() if any(not r.get(f) for f in METADATA[:6])],
                questions={k: r['question'] for k, r in rows.items() if r['status'] == 'question'})


def publish(path, data):
    try:
        atomic(path, data, replace=False)
    except FileExistsError:
        if path.read_bytes() != data:
            raise ValueError('Archive the previous snapshot first or export to a new directory.')


def export(run, dest):
    state = load(run)
    if not state['rows']:
        raise ValueError('No saved slots.')
    target = dest / 'inventory.csv'
    buf = io.StringIO(newline='')
    writer = csv.DictWriter(buf, FIELDS, extrasaction='ignore', lineterminator='\n')
    writer.writeheader()
    for _, r in sorted(state['rows'].items(), key=lambda item: int(item[0])):
        writer.writerow(dict(r, scan_id=state['scan_id']))
    data = buf.getvalue().encode()
    if target.exists() and target.read_bytes() != data:
        raise ValueError('Archive the previous snapshot first or export to a new directory.')
    for r in state['rows'].values():
        publish(dest / r['crop'], evidence(run, r))
    publish(target, data)


def capture(path):
    import drag
    adb = drag.adb_command()
    # Reject Wi-Fi serials and emulator transports even if the operator selected one.
    devpath = subprocess.check_output(adb + ['get-devpath'], timeout=10).strip()
    if not devpath.startswith(b'usb:'):
        raise ValueError('The pinned ADB transport is not USB.')
    drag.capture_ready(adb)
    data = subprocess.check_output(adb + ['exec-out', 'screencap', '-p'], timeout=15)
    import numpy as np
    image = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
    if not data.startswith(b'\x89PNG\r\n\x1a\n') or image is None or image.shape != (2340, 1080, 3):
        raise ValueError('Not a full 1080x2340 PNG.')
    with path.open('xb') as f:
        f.write(data)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='cmd', required=True)
    sub.add_parser('capture').add_argument('png', type=Path)
    for cmd in ('record', 'review', 'export', 'status'):
        q = sub.add_parser(cmd)
        q.add_argument('run', type=Path)
        if cmd in ('record', 'review'):
            q.add_argument('slot', type=int)
        if cmd == 'record':
            q.add_argument('grid'); q.add_argument('detail'); q.add_argument('col', type=int); q.add_argument('row', type=int)
            q.add_argument('--center-y', type=int); q.add_argument('--layout', choices=('popup', 'detail'), required=True)
        elif cmd == 'review':
            q.add_argument('note'); q.add_argument('--answer-name'); q.add_argument('--field', action='append', default=[])
        elif cmd == 'export':
            q.add_argument('dest', type=Path)
    a = p.parse_args()
    if a.cmd == 'capture':
        capture(a.png); return 0
    run = a.run.resolve()
    if a.cmd == 'status':
        state = load(run)
        print(json.dumps(progress(state), ensure_ascii=False))
        return 0
    lock = run / '.inventory.lock'
    with lock.open('x'):
        pass
    try:
        if a.cmd == 'export':
            export(run, a.dest)
        elif a.cmd == 'review':
            review(run, a.slot, a.note, a.answer_name, a.field)
        else:
            r = record(run, a.slot, a.grid, a.detail, a.col, a.row, a.center_y, a.layout,
                       screen.engine(), match_portrait.advisory_gallery())
            print(json.dumps(r, ensure_ascii=False))
            return 2 if r['status'] == 'question' else 0
    finally:
        lock.unlink()
    return 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    try:
        sys.exit(main())
    except (ValueError, OSError, KeyError, subprocess.SubprocessError) as exc:
        sys.exit(str(exc))
