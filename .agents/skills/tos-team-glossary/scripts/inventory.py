"""Record one inspected backpack slot. Only the explicit capture command opens ADB."""
import argparse
import csv
from datetime import datetime
from hashlib import sha256
import io
import json
from http.client import HTTPException
from pathlib import Path
import re
import subprocess
import sys
from uuid import uuid4

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / 'phone/tools'))
import ask_user
import review_queue
from card_identity import RACES, RULE_NUMBER_ATTRIBUTES, RULE_RANK, RULE_SKIN, atomic, character_match, split_title, close_name, identified, known_name, name_key, name_match
from glossary import NUMBER, NUMBER_CACHE, skin_card, skin_numbers, wiki_for_number
import build_portrait_dataset as portraits
import match_portrait
from ocr import normalize
from build_portrait_dataset import screen

FIELDS = ('snapshot', 'scan_id', 'slot', 'status', 'name', 'level', 'skill_level', 'card_id', 'attribute',
          'race', 'rarity', 'cd', 'hp', 'attack', 'recovery', 'crop', 'grid', 'detail',
          'grid_sha256', 'detail_sha256', 'ocr_name', 'portrait_name', 'distance', 'source')
METADATA = ('level', 'skill_level', 'card_id', 'attribute', 'race', 'rarity', 'cd', 'hp', 'attack', 'recovery')


def digest(data):
    return sha256(data).hexdigest()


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


ORB_HUES = {'火': 12, '光': 27, '木': 52, '水': 108, '暗': 146}  # OpenCV hue of the attribute orb ring


BANNER_BOTTOM = 125  # the chat ticker banner covers the top strip of the detail page down to about this row


def has_banner(image):
    """True when the chat ticker banner covers the top strip (anchors of scan_backpack, work order 46c)."""
    import scan_backpack  # late: scan_backpack imports this module
    return scan_backpack.has_ticker(image)


def orb_attribute(image, top=0):
    """Attribute from the colour of the orb in the top left corner of a full detail.

    The orb shimmers on newer game versions (2026.700), so its pixels are not byte-identical between
    captures and the exact hash fails. The ring colour is stable: median hue of the saturated ring
    pixels, accepted only when nearly all of them agree. Anything else gives no attribute.
    With a banner over the top strip, top is the first usable row: only the visible part of the ring counts."""
    hsv = cv2.cvtColor(image[20:190, 20:190], cv2.COLOR_BGR2HSV)
    yy, xx = np.mgrid[:170, :170]
    mask = (((yy - 85) ** 2 + (xx - 85) ** 2) <= 70 ** 2) & (hsv[..., 1] > 110) & (hsv[..., 2] > 90)
    mask[:max(0, top - 20)] = False
    if int(mask.sum()) < 300:
        return ''
    hue = hsv[..., 0][mask].astype(int)
    near = lambda ref: np.minimum(abs(hue - ref), 180 - abs(hue - ref))  # noqa: E731 (hue is circular)
    name = min(ORB_HUES, key=lambda k: float(np.median(near(ORB_HUES[k]))))
    close = near(ORB_HUES[name]) <= 10
    return name if float(np.median(near(ORB_HUES[name]))) <= 6 and float(close.mean()) >= .8 else ''


def detail_icons(image, banner=False):
    # Full-detail badges from the cards2 and dismantle8 archives. Unknown art has no match.
    attribute = {'dce8af06c969a2b8d4cfb415bd3605b2d9e27c6692626a883cb40949fa9f3566': '水',
                 'a6b993bac437a8f806ddbf9c15d2d456eddb1e3b45913ea1687d69da22c10b55': '火',
                 '79bab4c8a34873681b011b8813b342821cbb8eda460913fbaf8d0105b353ca34': '木',
                 'afd2df026b7bd4a6c0d8d4c8d9cf5dad3cf8ab7ec850d0493ea11196c32657ee': '光',
                 'db9b6b8edb980de055693aecec76058101f693dce04a463b9eed1a0d2b1fb686': '暗'}.get(
                     digest(image[60:145, 55:150].tobytes()), '') or orb_attribute(image, BANNER_BOTTOM if banner else 0)
    strip = cv2.cvtColor(image[65:107, 250:570], cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(strip, (77, 55, 130), (106, 255, 255))
    marks = sorted(tuple(map(int, box)) for box in cv2.connectedComponentsWithStats(mask)[2][1:] if box[4] > 20)
    # Accept only the complete three- and five-mark patterns seen in archived full details.
    valid = len(marks) in (3, 5) and all(abs(x - (25 + i * 28.8)) <= 2 and 11 <= y <= 13
                                        and 18 <= w <= 21 and 22 <= h <= 25 and 210 <= area <= 300
                                        for i, (x, y, w, h, area) in enumerate(marks))
    return attribute, str(len(marks)) if valid else ''


def details(reader, image, layout, weak_race=False):
    rows = portraits.detail_rows(reader, image) if layout == 'detail' else screen.rows(reader, image)
    identity = portraits.label_detail(reader, image, layout, full_rows=rows)
    banner = layout == 'detail' and has_banner(image)
    if banner:
        # The name area is under the banner: its text is banner text, never the card name.
        identity = dict(identity, ocr_name='', banner_ocr_name=identity['ocr_name'] or '')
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
    if not race and layout == 'detail' and weak_race:
        # The race is a closed list: a weak reading (score .6 to .78, e.g. 獸類 beside the paw icon) counts
        # only on request (retry of a pending row) and only when it equals one list entry exactly.
        x, y, X, Y = 600, 1000, 805, 1080
        race = unique(r for t, s, a, b in rows if s >= .6 and x <= a <= X and y <= b <= Y
                      for r in RACES if normalize(r) == normalize(t))
    # The cost (空間) next to the race: OCR text such as '1空間22' or '阿1空間20' (noise before the 1).
    space = unique(m[1] for t, s, a, b in rows if s >= .8 and 850 <= a <= 1080 and 1000 <= b <= 1085 and layout == 'detail'
                   if (m := re.fullmatch(r'.{0,3}?1?空間(\d{1,3})', t.replace(' ', ''))))
    # Read labeled text first. For a full detail, also inspect the dedicated icon regions.
    def labeled(pattern):
        return unique(m[1] for t, s, _, _ in rows if s >= .85 and (m := re.fullmatch(pattern, t.strip())))
    attr, rarity = (detail_icons(image, banner) if layout == 'detail' else ('', ''))
    def consistent(text, icon):
        return unique(v for v in (text, icon) if v)
    return dict(ocr_name=identity['ocr_name'] or '', name_unreadable='banner' if banner else '',
                **({'banner_ocr_name': identity['banner_ocr_name']} if banner else {}), level=identity['ocr_lv'] or '',
                card_id=identity['ocr_no'] or '', skill_level=skill, cd=cd, race=race, space=space,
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


STRONG_FUZZY = .8  # similarity of a fuzzy main-title match that is not checked against the skins


def skin_names(number, cache, fetch):
    """[(skin number, skin name)] of the skins (wiki field skinto) of a card number.

    Strict: a skin whose own template cannot be read or does not point back to this card, or an unknown skin list, gives no skin (never a guess)."""
    try:
        numbers = skin_numbers(number, cache, fetch)
    except (ValueError, OSError, HTTPException):
        return []
    found = []
    for n in numbers or ():
        try:
            skin = skin_card(n, cache, fetch)
        except (ValueError, OSError, HTTPException):
            skin = None
        if skin and skin['skinfrom'] == int(number):
            found.append((n, skin['name']))
    return found


def number_and_attributes(values, card):
    """True when a name that OCR cannot read still has a complete, matching cross-check (work order 54).

    The card number has 3 or more digits (the footer reading already needs its confidence score), and the
    attribute AND the race read from the detail equal the wiki, and the space (空間) read from the detail equals the wiki
    (review 54 M1: a rarity alone is no longer enough; a rarity that was read must equal the wiki too), and nothing read
    contradicts the wiki. A missing reading never qualifies."""
    if len(re.sub(r'\D', '', str(values.get('card_id', '')))) < 3:
        return False
    # A misread number can still agree on attribute, race, rarity and space (about 2.5 % of the neighbour numbers),
    # so a readable name must share at least one character with the wiki name; no name at all is not accepted here.
    seen_name = values.get('ocr_name', '')
    if not known_name(seen_name) or not set(name_key(seen_name)) & set(name_key(card['name'])):
        return False
    if not (values.get('attribute') and values.get('race')):
        return False
    if values['attribute'] != card['attribute'] or values['race'] != card['race']:
        return False
    seen_rarity = re.search(r'[1-9]', str(values.get('rarity', '')))
    seen_space = str(values.get('space', '') or '')
    if seen_rarity and seen_rarity[0] != str(card['rarity']):
        return False
    if seen_space and seen_space != str(card.get('space', '')):
        return False
    return bool(seen_space)   # the space was read and it equals the wiki (a different one returned False above)


def identify(values, cache, fetch):
    """The card NUMBER is the identity. Name, attribute, race and rarity are cross-checks:
    a missing reading never blocks, a fuzzy name is enough, a clear contradiction leaves the slot pending.
    The accepted row records the rule (exact / fuzzy name / number only) and the similarity."""
    number = values['card_id']
    if not NUMBER.fullmatch(str(number)):
        return {}, 'Unreadable card number.'
    try:
        card = wiki_for_number(number, cache, fetch)
    except (ValueError, OSError, HTTPException) as exc:
        return {}, f'Wiki entry unavailable for No. {number}: {exc}'
    if not card:
        return {}, f'No cached wiki entry for No. {number}.'
    unreadable = bool(values.get('name_unreadable'))  # banner text over the name: never use it
    observed = '' if unreadable else values.get('ocr_name', '')
    extra = {}
    match = name_match(observed, card['name'])
    if match is None or (match[0] != 'exact' and match[1] < STRONG_FUZZY):
        # A skin (造型) linked by the wiki entry beats a weak match on the main title (a strong one needs no
        # skin request).
        for skin_id, skin in (skin_names(number, cache, fetch) if known_name(observed) else ()):
            if (m := name_match(observed, skin)) and m[0] in ('exact', 'fuzzy name') and (match is None or m[1] >= match[1]):
                match, extra = (RULE_SKIN, m[1]), dict(skin_id=skin_id, skin=skin)
                break
    if match is None:
        match = character_match(observed, card['name'])
        if match:
            extra = dict(ocr_title=split_title(observed)[0], wiki_title=split_title(card['name'])[0])
    if match is None and number_and_attributes(values, card):
        match = (RULE_NUMBER_ATTRIBUTES, 0.0)  # the name is unreadable for OCR (e.g. 杨 for 楊戩 with a changed title)
    if match is None:
        return {}, 'OCR name does not match the wiki name: ' + card['name']
    for k in ('attribute', 'race'):
        if values.get(k) and values[k] != card[k]:
            return {}, f'Contradiction on {k}: detail={values[k]}, wiki={card[k]}.'
    if unreadable:
        if not (values.get('attribute') and values.get('race')):
            return {}, 'Name unreadable (banner), and attribute and race are not both read.'
        match = (RULE_NUMBER_ATTRIBUTES, 0.0)
    seen = re.search(r'[1-9]', str(values.get('rarity', '')))
    if seen and seen[0] != card['rarity']:
        return {}, f"Contradiction on rarity: detail={values['rarity']}, wiki={card['rarity']}."
    unread = [k for k in ('attribute', 'race', 'rarity') if not values.get(k)]
    return dict(name=card['name'], rarity=card['rarity'], ocr_rarity=values.get('rarity', ''),
                attribute=card['attribute'], race=card['race'], source=card['url'], status='agreed',
                match_rule=match[0], match_similarity=match[1], unchecked=unread, **extra), ''


def retry_identity(run, old, cache, fetch, reader=None):
    if old.get('review_id') or old.get('review_notes') or old['status'] not in ('pending', 'question'):
        return old
    values = {k: v for k, v in old.items()
              if k not in ('match_rule', 'match_similarity', 'unchecked', 'skin', 'skin_id', 'ocr_title', 'wiki_title')}
    if old['status'] == 'question':
        # The legacy OCR used a less restrictive number region. Read its saved detail again.
        values.update(details(reader or screen.engine(), screen.read_frame(saved(run, old['detail'])), old['layout']))
    if old.get('layout') == 'detail' and (not values.get('attribute') or 'name_unreadable' not in values):
        # An older scan could not read the shimmering attribute orb (exact hash), or did not look for the
        # chat banner. Read both from the saved detail.
        image = screen.read_frame(saved(run, old['detail']))
        banner = has_banner(image)
        if 'name_unreadable' not in values:
            values['name_unreadable'] = 'banner' if banner else ''
            if banner:
                values.update(banner_ocr_name=values.get('ocr_name', ''), ocr_name='')
        if not values.get('attribute'):
            values['attribute'] = detail_icons(image, banner)[0]
    accepted, reason = identify(values, cache, fetch)
    if (not accepted and old.get('layout') == 'detail' and 'space' not in values and reason.startswith('OCR name does not match')):
        # An older scan did not read the space and a weak race. Read both again from the saved detail and fill
        # only what is missing (an earlier reading is never replaced).
        again = details(reader or screen.engine(), screen.read_frame(saved(run, old['detail'])), 'detail', weak_race=True)
        values.update(space=again['space'], **{k: again[k] for k in ('race', 'rarity') if not values.get(k)})
        accepted, reason = identify(values, cache, fetch)
    return dict(values, status='pending', reason=reason) | accepted


def record(run, slot, grid, detail, col, row, y, layout, reader, gallery=None, *, cache=NUMBER_CACHE, fetch=False):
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
        updated = retry_identity(run, old, cache, fetch, reader)
        if updated != old:
            evidence(run, old)
            rows[slot] = updated
            store(run, state)
        return updated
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
    accepted, reason = identify(values, cache, fetch)
    label, distance = match_portrait.nearest(match_portrait.vector(crop), gallery) if gallery else ('', None)
    ok, png = cv2.imencode('.png', crop)
    if not ok:
        raise ValueError('Cannot encode portrait.')
    data = png.tobytes()
    rel = f'crops/{digest(data)}.png'
    atomic(run / rel, data)
    result = dict(snapshot=state['snapshot'], slot=slot, grid=gp.relative_to(run).as_posix(),
                  detail=dp.relative_to(run).as_posix(), col=col, row=row, center_y=y, layout=layout,
                  grid_sha256=hashes[0], detail_sha256=hashes[1], crop=rel, key=key, **values,
                  portrait_name=label, distance=distance, name='', status='pending', source='', reason=reason) | accepted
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


def check_question(run, row, meta):
    if (meta.get('kind') != 'portraits' or meta.get('slot') != row['slot'] or meta.get('frame') != row['grid_sha256']
            or meta.get('detail_hash') != row['detail_sha256'] or meta.get('col') != row['col']
            or meta.get('row') != row['row'] or meta.get('center_y') != row['center_y']
            or Path(meta['files']['grid']) != saved(run, row['grid']) or Path(meta['files']['detail']) != saved(run, row['detail'])):
        raise ValueError('The question does not match the saved slot evidence.')


def register_old_question(run, row, queue):
    # Preserve the original published link. Never copy a local answer or guess an item ID.
    old = run / 'review'; ref = row['question']
    matches = [k for k in review_queue.sheet(old) if ref == 'review/questions/question-' + digest(k.encode())[:24] + '.md']
    if len(matches) != 1 or not saved(run, ref).is_file(): raise ValueError('Cannot bind the old inventory question.')
    key, = matches; meta = review_queue.item(old, key); check_question(run, row, meta)
    index = review_queue.QuestionIndex(old)
    if key not in index.prompts or not index.recognition(key, meta): raise ValueError('Not a readable card-name question.')
    crop = portraits.portrait(screen.read_frame(saved(run, row['grid'])), row['col'], row['row'], row['center_y'])
    if digest(crop.tobytes()) != meta['crop_hash']: raise ValueError('The original portrait pixels changed.')
    if ask_user.record(queue, crop, meta) != key: raise ValueError('The review item ID changed.')
    if review_queue.item(queue, key) != meta: raise ValueError('Main queue has different item evidence.')
    dest = queue / 'questions' / Path(ref).name; raw = saved(run, ref).read_bytes()
    dest.parent.mkdir(exist_ok=True)
    if dest.exists():
        if dest.read_bytes() != raw: raise ValueError('Main queue has a different question summary.')
    else:
        atomic(dest, raw, replace=False)
    review_queue.register(queue, [key])
    return key


def questions(run, queue=review_queue.REVIEW, *, cache=NUMBER_CACHE, fetch=False):
    state = load(run)
    for r in state['rows'].values():
        if r['status'] not in ('pending', 'question') or r.get('review_id'):
            continue
        evidence(run, r)
        r.update(retry_identity(run, r, cache, fetch))
        if identified(r):
            evidence(run, r)
            store(run, state)
            continue
        if str(r.get('question', '')).startswith('review/questions/'):
            key = register_old_question(run, r, queue)
        else:
            _, (key,) = ask_user.ask(run, [f"{r['col']},{r['row']}"], card=True, image=r['grid'], detail=r['detail'],
                                     slot=r['slot'], center_y=r['center_y'], layout=r['layout'], review=queue, deferred=True)
        r.update(status='pending', review_id=key, question='http://127.0.0.1:8765/?id=' + key)
        store(run, state)  # A later failure must not lose earlier links.
    return progress(state)['questions']


def resolve(run, *, cache=NUMBER_CACHE, fetch=False):
    """Resolve every pending slot from the wiki cache (and, with fetch, read-only wiki requests) in one go.

    No phone, no review queue: a scan can run offline first and be resolved later. Slots that stay
    pending keep their reason."""
    state = load(run)
    resolved, still = [], []
    for slot, r in sorted(state['rows'].items(), key=lambda kv: int(kv[0])):
        if r['status'] not in ('pending', 'question') or r.get('review_id'):
            continue
        evidence(run, r)
        new = retry_identity(run, r, cache, fetch)
        state['rows'][slot] = new
        (resolved if identified(new) else still).append(slot)
    store(run, state)
    return dict(resolved=len(resolved), still_pending=[dict(slot=s, reason=state['rows'][s].get('reason', '')) for s in still],
                fetch=fetch, weakest_accepted=weakest(state, 10))


def weakest(state, count=10):
    """The accepted slots with the weakest name match (number only, then fuzzy by similarity), for an audit."""
    rows = [r for r in state['rows'].values() if r.get('match_rule')]
    rows.sort(key=lambda r: (RULE_RANK.get(r['match_rule'], 0), r.get('match_similarity', 0), int(r['slot'])))
    return [dict(slot=r['slot'], card_id=r.get('card_id'), rule=r['match_rule'], similarity=r.get('match_similarity'),
                 ocr_name=r.get('ocr_name', ''), wiki_name=r.get('name', ''), unchecked=r.get('unchecked', []))
            for r in rows[:count]]


def note_sources(r):
    return '; '.join(ref + '#' + checksum for ref, checksum in r.get('review_notes', []))


def noted_identity(run, r):
    noted = {}
    for ref, checksum in r.get('review_notes', []):
        raw = saved(run, ref).read_bytes()
        if digest(raw) != checksum:
            raise ValueError('Saved answer changed.')
        fields = metadata_fields(r, raw)
        noted.update((k, fields[k]) for k in ('card_id', 'race', 'attribute', 'rarity') if k in fields)
    # Withdrawing a name clears the export ID, not the number in its verified note.
    if any(str(r[k]) != v for k, v in noted.items() if k != 'card_id' or r[k]):
        raise ValueError('Stored metadata does not match the latest slot-bound note.')
    return noted


def accept_answer(r, name, cache, noted=None):
    noted = noted or {}
    number = noted['card_id'] if 'card_id' in noted else r.setdefault('ocr_card_id', r['card_id'])
    card = None
    if number:
        try:
            card = wiki_for_number(number, cache, False)
        except (ValueError, OSError):
            pass  # An invalid or unreadable cache does not confirm the number.
    if card and name_key(card['name']) != name_key(name):
        card = None
    r['card_id'] = number if card else ''
    if 'card_id' in noted:
        # Older checkpoints copied the noted number without comparing the page name.
        r['checked_note_number'] = number
    unresolved = []
    for field in ('race', 'attribute'):
        if field in noted:
            continue
        reading = r.setdefault('ocr_' + field, r[field])
        if card and reading == card[field]:
            r[field] = reading
        else:
            r[field] = ''
            unresolved.append(field)
    if 'rarity' not in noted:
        reading = r.setdefault('ocr_rarity', r.get('rarity', ''))
        r['rarity'] = reading or (card['rarity'] if card else '')
    r.update(name=name, status='answered', metadata_review=unresolved)


def answer_time(text):
    stamp = datetime.fromisoformat(text)
    if stamp.utcoffset() is None: raise ValueError('Missing time zone on the page answer.')
    return stamp


def answers(run, queue=review_queue.REVIEW, *, cache=NUMBER_CACHE):
    state = load(run); labels = review_queue.sheet(queue); index = review_queue.QuestionIndex(queue); count = 0
    for slot, r in state['rows'].items():
        key = r.get('review_id')
        if r['status'] not in ('pending', 'question', 'answered') or not key:
            continue
        entry = labels.get(key, {})
        if not review_queue.answered(entry, None) or entry.get('answer'):
            if r.get('source') or r['status']=='answered': raise ValueError('The imported page answer is unavailable.')
            continue
        url = 'http://127.0.0.1:8765/?id=' + key
        if slot != r['slot'] or url != r['question']: raise ValueError('Wrong slot or question link.')
        label = entry['label']; stamp = answer_time(entry['time'])
        name = '' if name_key(label)=='unknown' else label
        if name and not known_name(name): raise ValueError('Enter a card name or unknown.')
        # Older imports already record the page URL and time before any metadata note references.
        source, sep, notes = r['source'].partition('; ')
        if source or r['status']=='answered':
            if not source.startswith(url+' '): raise ValueError('Cannot identify the prior page answer.')
            prior = answer_time(source[len(url)+1:])
            if stamp < prior or (stamp == prior and name != r['name']):
                raise ValueError('The page answer is older than the checkpoint or conflicts at the same time.')
            if stamp == prior: continue
        elif not name:
            continue  # An initial unknown does not confirm a slot.
        evidence(run, r)
        item = review_queue.item(queue, key)
        check_question(run, r, item)
        if not index.recognition(key, item) or entry['evidence'] != item['files']['grid']:
            raise ValueError('Expected a page answer to the exact card-name question.')
        noted = noted_identity(run, r)
        if name:
            accept_answer(r, name, cache, noted)
            r['reason'] = ''
        else:
            r.setdefault('ocr_card_id', r['card_id'])
            if 'ocr_rarity' in r and 'rarity' not in noted:
                r['rarity'] = r['ocr_rarity']
            r.update(name='', status='pending', card_id='', reason='The user withdrew the card name.')
        if not source:
            notes = note_sources(r)
            sep = '; ' if notes else ''
        r['source'] = url + ' ' + entry['time'] + sep + notes
        count += 1
    if count:
        store(run, state)
    return count


def metadata_fields(r, raw):
    fields = {}
    for line in raw.decode('utf-8-sig').splitlines():
        if not line.strip():
            continue
        key, sep, value = line.partition('=')
        if (not sep or not value.strip() or key in fields or
                key not in ('slot', 'detail_sha256', 'source', *METADATA)):
            raise ValueError('Use one field=value record with no repeated fields.')
        fields[key] = value
    if fields.get('slot') != r['slot'] or fields.get('detail_sha256') != r['detail_sha256']:
        raise ValueError('Bind the metadata note to the exact slot and detail hash.')
    return fields


def review(run, slot, answer, name, corrections, *, cache=NUMBER_CACHE):
    state = load(run)
    r = state['rows'][portraits.inventory_slot(slot)]
    if name is not None or not identified(r): raise ValueError('Use a review-page answer for the name. Notes are for metadata only.')
    evidence(run, r)
    p = saved(run, answer)
    raw = p.read_bytes()
    fields = metadata_fields(r, raw)
    check_number = r['status'] == 'answered' and 'card_id' in fields
    if check_number and 'metadata_review' not in r:
        raise ValueError('For an older import, save the name on the page again and use answers before a number note.')
    required = {f'{k}={fields[k]}' for k in METADATA if k in fields}
    if set(corrections) != required or len(corrections) != len(required):
        raise ValueError('Each metadata correction needs one exact field=value line in the note.')
    for k in ('card_id', 'race', 'attribute'):
        if k in fields:
            r.setdefault('ocr_' + k, r[k])
    for item in corrections:
        k, _, v = item.partition('=')
        valid = {'card_id': bool(NUMBER.fullmatch(v)), 'race': v in RACES, 'attribute': v in ('水', '火', '木', '光', '暗'),
                 'rarity': bool(re.fullmatch(r'[1-9]', v)),
                 'level': bool(re.fullmatch(r'(?:[1-9]\d{0,2}(?:(?:/[1-9]\d{0,2})| MAX)?|MAX)', v))}
        if not valid.get(k, bool(re.fullmatch(r'[0-9]{1,6}', v))):
            raise ValueError(f'Invalid {k}. Leave unreadable values blank.')
        r[k] = v
        if k in r.get('metadata_review', []):
            r['metadata_review'].remove(k)
    ref, checksum = p.relative_to(run).as_posix(), digest(raw)
    notes = r.setdefault('review_notes', [])
    if not notes or notes[-1] != [ref, checksum]:
        notes.append([ref, checksum])
        r['source'] += ('; ' if r['source'] else '') + ref + '#' + checksum
    if 'card_id' in fields and r['status'] == 'agreed':
        # A number note is not a second automatic identification. Require a page answer.
        noted = noted_identity(run, r)
        for field in ('race', 'attribute'):
            if field not in noted:
                r.setdefault('ocr_' + field, r[field])
                r[field] = ''
        if 'rarity' not in noted:
            r['rarity'] = r.get('ocr_rarity', '')
        r.update(status='pending', name='', card_id='', source='', reason='Confirm the name after the number note.')
    elif check_number:
        accept_answer(r, r['name'], cache, noted_identity(run, r))
    store(run, state)


def cache_number(run, slot, cache, fetch):
    slot = portraits.inventory_slot(slot)
    r = load(run)['rows'][slot]
    if r['slot'] != slot:
        raise ValueError('Wrong slot in the checkpoint.')
    evidence(run, r)
    number = noted_identity(run, r).get('card_id')
    if not number:
        raise ValueError('This slot has no number note.')
    card = wiki_for_number(number, cache, fetch)
    if not card:
        raise ValueError(f'No cached entry for No. {number}. Use --fetch only with network approval.')
    return card


def progress(state):
    rows, anchor = state['rows'], state.get('anchor')
    total = int(anchor[0].split('/')[0]) if anchor else 0
    expected = set(range(1, total + 1))
    accepted = {int(k) for k, r in rows.items() if identified(r)}
    missing = sorted(expected - accepted)
    return dict(anchor=anchor, accepted=len(accepted), expected=total, next_unresolved=next(iter(missing), None),
                all_names_recorded=bool(anchor) and accepted == expected,
                metadata_incomplete=[k for k, r in rows.items() if any(not r.get(f) for f in METADATA[:6])],
                metadata_review={k: r['metadata_review'] for k, r in rows.items() if identified(r) and r.get('metadata_review')},
                next_unscanned=min(expected - set(map(int, rows)), default=None),
                pending={k: r.get('reason', 'Legacy question.') for k, r in rows.items() if not identified(r)},
                questions={k: r['question'] for k, r in rows.items() if not identified(r) and r.get('question')})


def publish(path, data):
    try:
        atomic(path, data, replace=False)
    except FileExistsError:
        if path.read_bytes() != data:
            raise ValueError('Archive the previous snapshot first or export to a new directory.')


def check_export_answers(run, rows, queue):
    for slot, r in rows.items():
        if r['status'] == 'agreed' and r.get('review_notes') and 'card_id' in noted_identity(run, r):
            raise ValueError(f'Slot {slot}: use review with the number note again, then use questions.')
    # An imported withdrawal is pending but still has a page revision in its source.
    imported = [(s, r) for s, r in rows.items() if r.get('review_id') and (r['status'] == 'answered' or r.get('source'))]
    if not imported:
        return
    labels = review_queue.sheet(queue)
    index = review_queue.QuestionIndex(queue)
    for slot, r in imported:
        key = r['review_id']; entry = labels.get(key, {})
        url = 'http://127.0.0.1:8765/?id=' + key
        label = entry.get('label') or ''
        same_answer = (r['status'] == 'answered' and 'metadata_review' in r and r['name'] == label
                       or r['status'] == 'pending' and not r['name'] and name_key(label) == 'unknown')
        if (not same_answer or slot != r['slot'] or r['question'] != url
                or not review_queue.answered(entry, None) or entry.get('answer')
                or r['source'].partition('; ')[0] != url + ' ' + entry['time']):
            raise ValueError(f'Slot {slot}: review the page answer and use answers before export. '
                             'For an older import, save the name on the page again first.')
        item = review_queue.item(queue, key)
        check_question(run, r, item)
        if not index.recognition(key, item) or entry['evidence'] != item['files']['grid']:
            raise ValueError(f'Slot {slot}: the page answer no longer matches the card question.')
        if r['status'] == 'answered' and r.get('review_notes'):
            if noted_identity(run, r).get('card_id') != r.get('checked_note_number'):
                raise ValueError(f'Slot {slot}: use review with the latest number note again before export.')


def export(run, dest, *, queue=review_queue.REVIEW):
    state = load(run)
    if not state['rows']:
        raise ValueError('No saved slots.')
    check_export_answers(run, state['rows'], queue)
    target = dest / 'inventory.csv'
    buf = io.StringIO(newline='')
    writer = csv.DictWriter(buf, FIELDS, extrasaction='ignore', lineterminator='\n')
    writer.writeheader()
    for _, r in sorted(state['rows'].items(), key=lambda item: int(item[0])):
        writer.writerow(dict(r, source=r['source'] or note_sources(r), scan_id=state['scan_id']))
    data = buf.getvalue().encode()
    if target.exists() and target.read_bytes() != data:
        raise ValueError('Archive the previous snapshot first or export to a new directory.')
    for r in state['rows'].values():
        publish(dest / r['crop'], evidence(run, r))
    publish(target, data)


def require_usb(adb):
    # Reject Wi-Fi serials and emulator transports even if the operator selected one.
    devpath = subprocess.check_output(adb + ['get-devpath'], timeout=10).strip()
    serial = adb[adb.index('-s') + 1] if '-s' in adb else ''
    if not serial or ':' in serial: raise ValueError('The pinned ADB transport is not USB.')
    if not devpath.startswith(b'usb:'):
        # adb on Windows reports 'unknown' for USB devices. Accept the pinned serial only when
        # it is not a network address and adb's USB selector (-d) returns the same serial.
        if devpath != b'unknown':
            raise ValueError('The pinned ADB transport is not USB.')
        import adb_seam   # work order 69: the one seam that decides which adb is started
        usb = subprocess.run(adb_seam.program() + ['-d', 'get-serialno'], capture_output=True, timeout=10)
        if usb.returncode != 0 or usb.stdout.rstrip(b'\r\n') != serial.encode():
            raise ValueError('The pinned ADB transport is not USB.')


def capture(path):
    import drag
    adb = drag.adb_command()
    require_usb(adb)
    drag.capture_ready(adb)
    data = subprocess.check_output(adb + ['exec-out', 'screencap', '-p'], timeout=15)
    import numpy as np
    image = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
    if not data.startswith(b'\x89PNG\r\n\x1a\n') or image is None or image.shape != (2340, 1080, 3):
        raise ValueError('Not a full 1080x2340 PNG.')
    with path.open('xb') as f:
        f.write(data)


def _help(topic):
    import sys
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8', errors='replace')
    return (Path(__file__).resolve().parents[4]/'.agents/skills/tos-phone-tour/scripts/help'/f'{topic}.txt').read_text(encoding='utf-8')


def main():
    p = argparse.ArgumentParser(epilog=_help('inventory'), formatter_class=argparse.RawDescriptionHelpFormatter, description=__doc__)
    sub = p.add_subparsers(dest='cmd', required=True)
    sub.add_parser('capture').add_argument('png', type=Path)
    for cmd in ('record', 'questions', 'answers', 'review', 'export', 'status', 'cache-number', 'resolve'):
        q = sub.add_parser(cmd)
        q.add_argument('run', type=Path)
        if cmd in ('record', 'review', 'cache-number'):
            q.add_argument('slot', type=int)
        if cmd == 'record':
            q.add_argument('grid'); q.add_argument('detail'); q.add_argument('col', type=int); q.add_argument('row', type=int)
            q.add_argument('--center-y', type=int); q.add_argument('--layout', choices=('popup', 'detail'), required=True)
            q.add_argument('--fetch', action='store_true', help='Fetch missing numbered wiki entries.')
            q.add_argument('--portrait', action='store_true', help='Save an advisory portrait reading.')
        elif cmd in ('questions', 'cache-number', 'resolve'):
            q.add_argument('--fetch', action='store_true', help='Fetch a missing numbered wiki entry.')
            if cmd == 'resolve':
                q.add_argument('--cache', type=Path, default=NUMBER_CACHE, help='Numbered wiki cache directory.')
        elif cmd == 'review':
            q.add_argument('note'); q.add_argument('--field', action='append', default=[])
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
        if a.cmd == 'cache-number':
            print(json.dumps(cache_number(run, a.slot, NUMBER_CACHE, a.fetch), ensure_ascii=False))
        elif a.cmd == 'export':
            export(run, a.dest)
        elif a.cmd == 'resolve':
            print(json.dumps(resolve(run, cache=a.cache, fetch=a.fetch), ensure_ascii=False))
        elif a.cmd == 'questions':
            print(json.dumps(questions(run, fetch=a.fetch), ensure_ascii=False))
        elif a.cmd == 'answers':
            print(f'Accepted page answers: {answers(run)}')
        elif a.cmd == 'review':
            review(run, a.slot, a.note, None, a.field)
        else:
            r = record(run, a.slot, a.grid, a.detail, a.col, a.row, a.center_y, a.layout,
                       screen.engine(), match_portrait.advisory_gallery() if a.portrait else None, fetch=a.fetch)
            print(json.dumps(r, ensure_ascii=False))
            return 0  # A pending identity is a saved slot, not a scan error.
    finally:
        lock.unlink()
    return 0


if __name__ == '__main__':
    # Both streams: a card name in an error message must not crash a cp1252 console ('charmap').
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    try:
        sys.exit(main())
    except (ValueError, OSError, KeyError, HTTPException, subprocess.SubprocessError) as exc:
        sys.exit(str(exc))
