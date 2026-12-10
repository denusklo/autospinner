"""Build a per-card reference. Network access requires the explicit --fetch option."""
import argparse
import csv
from hashlib import sha256
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
import time
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from card_identity import ROOT, RACES, atomic, identified, known_name, name_key

API = 'https://tos.fandom.com/zh/api.php'
UNKNOWN_ICON = '[unknown icon: effect incomplete]'
# Use only explicit game labels. An image filename is not a skill condition.
ICON_LABEL = re.compile(r'(?:[水火木光暗心](?:屬性|強化符石|符石)?|人類|獸類|妖精類|龍類|神族|魔族|機械族|生命力|攻擊力|回復力)')


class Visible(HTMLParser):
    def __init__(self):
        super().__init__()
        self.words = []
        self.hidden = 0
        self.tables = []
        self.open_tables = []
        self.heading = None

    def handle_starttag(self, tag, attrs):
        if tag in ('style', 'script'):
            self.hidden += 1
        elif self.hidden:
            return
        elif tag == 'table':
            if self.open_tables:
                outer = self.open_tables[-1]
                outer['nested'] = True
                outer['ranges'].append((outer['start'], len(self.words)))
            self.open_tables.append(dict(headers=[], nested=False, ranges=[], start=len(self.words)))
        elif tag == 'th' and self.open_tables:
            if self.heading is not None:
                raise ValueError('Overlapping wiki table headings.')
            self.heading = len(self.words)
        elif tag == 'img':
            labels = dict(attrs)
            label = (labels.get('alt') or labels.get('title') or '').strip()
            self.words.append(label if ICON_LABEL.fullmatch(label) else UNKNOWN_ICON)

    def handle_endtag(self, tag):
        if tag in ('style', 'script'):
            self.hidden -= 1
        elif not self.hidden and self.open_tables:
            if tag == 'th' and self.heading is not None:
                self.open_tables[-1]['headers'].append((self.heading, len(self.words)))
                self.heading = None
            elif tag == 'table':
                if self.heading is not None:
                    raise ValueError('Incomplete wiki table heading.')
                table = self.open_tables.pop()
                table['ranges'].append((table['start'], len(self.words)))
                self.tables.append((table, len(self.words)))
                if self.open_tables:
                    self.open_tables[-1]['start'] = len(self.words)

    def skill_sections(self):
        if self.open_tables:
            raise ValueError('Incomplete wiki table.')
        sections = {'主動技': [], '隊長技': [], '隊伍技': []}
        for table, end in self.tables:
            boundaries = []
            for start, stop in table['headers']:
                heading = ''.join(self.words[start:stop])
                match = re.fullmatch(r'(主動技|隊長技|隊伍技)能?(?:[一二三ⅠⅡⅢ])?(?:名稱)?', heading)
                if match:
                    if table['nested']:
                        raise ValueError('Nested skill table requires review.')
                    boundaries.append((start, stop, match[1]))
                elif heading in ('來源', '備註'):
                    boundaries.append((start, stop, None))
            # Only an actual heading or the table end can end a skill. Links stay in the effect.
            for (_, stop, kind), (limit, _, _) in zip(boundaries, boundaries[1:] + [(end, end, None)]):
                if kind:
                    value = ' '.join(self.words[stop:limit]).removeprefix('名稱 ').strip()
                    if not value:
                        raise ValueError('Empty wiki skill section.')
                    sections[kind].append(value)
        if not any(sections.values()):
            raise ValueError('No recognized wiki skill table headings. Review the source.')
        return sections

    def handle_data(self, data):
        if not self.hidden:
            self.words.extend(data.split())


def url(title, prop):
    return API + '?' + urlencode(dict(action='parse', page=title, prop=prop, format='json'))


def request_url(address):
    req = Request(address, headers={'User-Agent': 'TosTeamGlossary/1.0 (card reference)'})
    with urlopen(req, timeout=20) as response:
        return json.load(response)


def request_retry(address, *, sleep=time.sleep, tries=5):
    """request_url, but HTTP 429 (the wiki throttles) waits (Retry-After, else 5, 10, 20, 40 s) and tries again."""
    for i in range(tries):
        try:
            return request_url(address)
        except HTTPError as exc:
            if exc.code != 429 or i == tries - 1:
                raise
            try:
                wait = float(exc.headers.get('Retry-After', '')) if exc.headers else 0
            except ValueError:
                wait = 0
            sleep(min(max(wait, 5 * 2 ** i), 120))


def request(title, prop):
    return request_url(url(title, prop))


NUMBER_CACHE = ROOT / 'phone/datasets/cards/wiki-by-number'
NUMBER = re.compile(r'[1-9][0-9]{0,5}')
IDENTITY = re.compile(r'名稱 (.{1,80}?) 屬性 ([水火木光暗]) 編號 ([0-9]{1,6}) 稀有 ([1-9])\s*[★星] 空間 [0-9]+ 種族 (\S+) 系列 ')


def wiki_for_number(number, cache=NUMBER_CACHE, fetch=False):
    """Render the numbered 圖鑑 template. Never search by the OCR name."""
    if not NUMBER.fullmatch(str(number)):
        raise ValueError('Invalid card number.')
    number = int(number)
    address = API + '?' + urlencode(dict(action='parse', text='{{%03d|圖鑑}}' % number,
                                          contentmodel='wikitext', prop='text', format='json'))
    path = cache / f'{number}.json'
    try:
        packet = json.loads(path.read_bytes())
    except FileNotFoundError:
        if not fetch:
            return None
    else:
        if not isinstance(packet, dict) or packet.get('url') != address or not isinstance(packet.get('identity'), str):
            raise ValueError('Invalid numbered wiki cache.')
        match = IDENTITY.fullmatch(packet['identity'])
        return numbered_identity(number, match, address)

    try:
        html = request_retry(address)['parse']['text']['*']
    except (TypeError, KeyError) as exc:
        raise ValueError('No rendered wiki entry.') from exc
    if not isinstance(html, str):
        raise ValueError('No rendered wiki entry.')
    parser = Visible(); parser.feed(html); parser.close()
    if parser.open_tables:
        raise ValueError('Incomplete wiki table.')
    matches = [match for table, _ in parser.tables for start, end in table['ranges']
               for match in IDENTITY.finditer(' '.join(parser.words[start:end]) + ' ')]
    entry = numbered_identity(number, matches[0] if len(matches) == 1 else None, address)
    atomic(path, (json.dumps(dict(url=address, identity=matches[0][0]), ensure_ascii=False) + '\n').encode())
    return entry


SKIN_LIST = re.compile(r'\d{1,6}(?:\s*,\s*\d{1,6})*')
SKIN_EMPTY_MAX_AGE_S = 30 * 86400   # a cached "no skins" answer is asked again (with fetch) after 30 days: new skins appear (review 51)


def skin_numbers(number, cache=NUMBER_CACHE, fetch=False):
    """Card numbers of the skins (造型) the wiki template of this card links with `skinto`, or None when unknown.

    Cached as {number}-skins.json (url + list). A cache file is the only offline source; with fetch one
    read-only request of Template:NNN (wikitext) is made."""
    if not NUMBER.fullmatch(str(number)):
        raise ValueError('Invalid card number.')
    number = int(number)
    address = API + '?' + urlencode(dict(action='parse', prop='wikitext', redirects=1, page='Template:%03d' % number,
                                          format='json'))
    path = cache / f'{number}-skins.json'
    try:
        packet = json.loads(path.read_bytes())
    except FileNotFoundError:
        if not fetch:
            return None
    else:
        if not isinstance(packet, dict) or packet.get('url') != address or not isinstance(packet.get('skinto'), list) \
                or not all(isinstance(v, int) and v > 0 for v in packet['skinto']):
            raise ValueError('Invalid skin cache.')
        if packet['skinto'] or not fetch or time.time() - path.stat().st_mtime <= SKIN_EMPTY_MAX_AGE_S:
            return packet['skinto']
    try:
        text = request_retry(address)['parse']['wikitext']['*']
    except (TypeError, KeyError) as exc:
        raise ValueError('No wikitext for the card template.') from exc
    if not isinstance(text, str):
        raise ValueError('No wikitext for the card template.')
    found = re.findall(r'^\|\s*skinto\s*=(.*)$', text, re.M)
    if len(found) > 1:
        raise ValueError('More than one skinto field.')
    value = found[0].strip() if found else ''
    if value and not SKIN_LIST.fullmatch(value):
        raise ValueError('Unreadable skinto field.')
    skins = [int(v) for v in re.findall(r'\d+', value)]
    atomic(path, (json.dumps(dict(url=address, skinto=skins), ensure_ascii=False) + '\n').encode())
    return skins


def skin_card(number, cache=NUMBER_CACHE, fetch=False):
    """Name, attribute and race of a skin card (its own Template:NNNN, fields name/attr/race/skinfrom), or None.

    A skin has no 圖鑑 table, so wiki_for_number cannot read it. Cached as {number}-skincard.json. The
    entry is refused when it has no name, a different id or no `skinfrom` (new skin templates have no
    `skin = 1` field; the card's `skinto` plus this `skinfrom` is the two-way proof)."""
    if not NUMBER.fullmatch(str(number)):
        raise ValueError('Invalid card number.')
    number = int(number)
    address = API + '?' + urlencode(dict(action='parse', prop='wikitext', redirects=1, page='Template:%03d' % number,
                                          format='json'))
    path = cache / f'{number}-skincard.json'
    try:
        packet = json.loads(path.read_bytes())
    except FileNotFoundError:
        if not fetch:
            return None
    else:
        if not isinstance(packet, dict) or packet.get('url') != address or not known_name(packet.get('name')) \
                or not isinstance(packet.get('skinfrom'), int):
            raise ValueError('Invalid skin card cache.')
        return dict(id=number, name=packet['name'], attribute=packet.get('attr'), race=packet.get('race'),
                    skinfrom=packet['skinfrom'], url=address)
    try:
        text = request_retry(address)['parse']['wikitext']['*']
    except (TypeError, KeyError) as exc:
        raise ValueError('No wikitext for the skin template.') from exc
    if not isinstance(text, str):
        raise ValueError('No wikitext for the skin template.')
    fields = {}
    for m in re.finditer(r'^\|\s*(\w+)\s*=(.*)$', text, re.M):
        fields.setdefault(m[1], m[2].strip())
    if not re.fullmatch(r'\d{1,6}', fields.get('skinfrom', '')) \
            or not known_name(fields.get('name')) or str(fields.get('id')) != str(number):
        raise ValueError('Not a skin card template.')
    packet = dict(url=address, name=fields['name'], attr=fields.get('attr'), race=fields.get('race'),
                  skinfrom=int(fields['skinfrom']))
    atomic(path, (json.dumps(packet, ensure_ascii=False) + '\n').encode())
    return dict(id=number, name=packet['name'], attribute=packet['attr'], race=packet['race'],
                skinfrom=packet['skinfrom'], url=address)


def numbered_identity(number, match, address):
    if not match or int(match[3]) != number or match[5] not in RACES or not known_name(match[1]) or UNKNOWN_ICON in match[1]:
        raise ValueError('Missing, ambiguous or different wiki card table.')
    space = re.search(r'空間 ([0-9]+) 種族', match.string)  # the cost of the card, a second cross-check for the detail page
    return dict(id=number, name=match[1], attribute=match[2], race=match[5], rarity=match[4], url=address,
                space=space[1] if space else '')


def card_page(name, raw, rendered, expected_ids):
    a, b = raw['parse'], rendered['parse']
    if any(name_key(p['title']) != name_key(name) for p in (a, b)) or a['pageid'] != b['pageid']:
        raise ValueError('Different card page. Do not use this record.')
    text = a['wikitext']['*']
    ids = set(re.findall(r'\{\{\s*(\d+)\s*\|\s*圖鑑\s*\}\}', text))
    visible = Visible(); visible.feed(b['text']['*']); visible.close()
    body = ' '.join(visible.words)
    # The card table, not a neighbor number or a story mention, establishes identity.
    identity = re.search(r'名稱 (.{1,80}?) 屬性 ([水火木光暗]) 編號 (\d+) 稀有 (\d)\s*[★星] 空間 \d+ 種族 (\S+) 系列 (.{1,80}?) 最大 Lv', body)
    if not identity or name_key(identity[1]) != name_key(name):
        raise ValueError('Missing or different identity in the card table.')
    ident = int(identity[3])
    if {int(i) for i in ids} != {ident} or expected_ids - {ident}:
        raise ValueError('Different wiki or inventory card number.')
    sections = visible.skill_sections()
    active, leader, team = (sections[key] for key in ('主動技', '隊長技', '隊伍技'))
    missing_cd = False
    for i, skill in enumerate(active):
        # CD in another skill or in an effect such as 'reduce CD 3' is not this skill's cooldown.
        header = skill.partition('效果')[0]
        if not re.search(r'(?:^|\s)(?:初始|最小)?CD\s*[:：]?\s*\d+(?=\s|$)', header, re.I):
            active[i] = skill + ' [CD unknown]'
            missing_cd = True
    return dict(id=ident, attribute=identity[2], rarity=identity[4], race=identity[5], series=identity[6],
                active=' / '.join(active), leader=' / '.join(leader), team=' / '.join(team),
                incomplete=missing_cd or any(UNKNOWN_ICON in s for s in (*active, *leader, *team)),
                url=url(a['title'], 'wikitext'))


def inventory_rows(path):
    with path.open(encoding='utf-8-sig', newline='') as f:
        rows = list(csv.DictReader(f))
    if (not rows or not rows[0]['snapshot'] or len({(r['snapshot'], r.get('scan_id')) for r in rows}) != 1
            or len({int(r['slot']) for r in rows}) != len(rows)):
        raise ValueError('Use one nonempty snapshot with distinct inventory slots.')
    return rows


def accepted(path):
    return [r for r in inventory_rows(path) if identified(r)]


def wiki_for(name, ids, cache, fetch=False):
    title = re.sub(r'\s*[・·‧]\s*', ' ‧ ', name)
    file = cache / (sha256(title.encode()).hexdigest() + '.json')
    if fetch:
        raw, rendered = request(title, 'wikitext'), request(title, 'text')
        packet = json.dumps([raw, rendered], ensure_ascii=False).encode()
        try:
            entry = card_page(name, raw, rendered, ids)
        except (KeyError, ValueError):
            atomic(cache / (file.stem + '-review-' + sha256(packet).hexdigest()[:16] + '.json'), packet)
            raise
        atomic(file, packet)
        return entry
    raw, rendered = json.loads(file.read_bytes())
    return card_page(name, raw, rendered, ids)


def render(inventory, cache, fetch):
    all_rows = inventory_rows(inventory)
    rows = [r for r in all_rows if identified(r)]
    unresolved = sorted((r['slot'] for r in all_rows if not identified(r)), key=int)
    lines = ['# Card glossary', '', 'Snapshot: ' + all_rows[0]['snapshot']]
    if all_rows[0].get('scan_id'):
        lines.append('Scan ID: ' + all_rows[0]['scan_id'])
    if unresolved:
        lines.append('Unresolved slots: ' + ', '.join(unresolved))
    lines += ['', 'A blank or unknown field is not proof that the card has no skill.', '']
    missing = len(unresolved)
    for name in sorted({r['name'] for r in rows}):
        copies = [r for r in rows if r['name'] == name]
        link = url(re.sub(r'\s*[・·‧]\s*', ' ‧ ', name), 'wikitext')
        lines += ['## ' + name, '', 'Inventory slots: ' + ', '.join(r['slot'] for r in copies) + f'. [Wiki API]({link})', '']
        try:
            d = wiki_for(name, {int(r['card_id']) for r in copies if r['card_id']}, cache, fetch)
        except (OSError, ValueError, KeyError) as exc:
            lines += ['Wiki record unavailable: ' + (str(exc) if not isinstance(exc, FileNotFoundError) else 'not cached') + '.', '']
            missing += 1
            continue
        lines += [f"[Card {d['id']}]({d['url']}) | {d['attribute']} | {d['race']} | {d['rarity']}★ | {d['series']}", '',
                  '- Leader: ' + (d['leader'] or 'unknown'), '- Active and CD: ' + (d['active'] or 'unknown'),
                  '- Team skill: ' + (d['team'] or 'unknown'), '']
        if not d['leader'] or not d['active'] or not d['team'] or d['incomplete']:
            missing += 1
    return '\n'.join(lines) + '\n', missing


def _help(topic):
    import sys
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8', errors='replace')
    return (Path(__file__).resolve().parents[4]/'.agents/skills/tos-phone-tour/scripts/help'/f'{topic}.txt').read_text(encoding='utf-8')


def main():
    p = argparse.ArgumentParser(epilog=_help('inventory'), formatter_class=argparse.RawDescriptionHelpFormatter, description=__doc__)
    p.add_argument('inventory', type=Path); p.add_argument('cache', type=Path); p.add_argument('output', type=Path)
    p.add_argument('--fetch', action='store_true')
    a = p.parse_args()
    result, missing = render(a.inventory, a.cache, a.fetch)
    atomic(a.output, result.encode()); print(f'Items that need review: {missing}.')
    return 2 if missing else 0


if __name__ == '__main__':
    sys.exit(main())
