"""Information for the user: which low-rarity cards of a scan are probably safe to dismantle. READ-ONLY, no phone.

    dismantle_candidates.py [--inventory CSV] [--crops-from SCAN_RUN] [--cache DIR] [--out MD] [--offline]

Input: an exported inventory (default phone/datasets/cards-export-20261209/inventory.csv). Candidates = rarity 1 to 3 (rows
without a rarity: the rarity of the wiki record of their card number; such rows are only ever `unknown`, their identity is
pending). For each candidate:
  - team: a 使用中 or 代表 tag on its portrait in the scan (matched on the saved crop; a card in a team of the scan);
  - the wiki record Template:<No.> (evo, evoto, source, stage, series, skill, rare), fetched with curl (read-only, retries
    with a wait on HTTP 429 and on empty answers) and cached as raw text in --cache;
  - the wiki pages 進化素材, 強化素材 and 技能提升技巧 (lists of evolution, fodder and skill-up materials).
Verdict:
  keep    in a team, or listed as evolution or skill material, or its record says limited / event / reward (限定, 活動, 週年, 周歲,
          獎賞, 合作, 紀念 ...), or its evolved form is owned;
  unknown the wiki could not be read, wiki and scan disagree (rarity or name), the identity is pending, the card can be evolved
          (evoto) into a card that is not owned, or it belongs to a series of which the user owns many high-rarity cards;
  safe    none of the above (rarity 1-3, not in a team, no other use found in these sources).
Limits: the scan does not know favourite marks or locks; the scan is older than the phone (cards were summoned, dismantled or
moved to the material backpack since); "no other use found" covers only the sources above. A duplicate is no permission.
"""
import argparse
import csv
from datetime import datetime
import json
from pathlib import Path
import re
import subprocess
import sys
import time
import urllib.parse

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
API = 'https://tos.fandom.com/zh/api.php'
DEFAULT_INVENTORY = ROOT / 'phone/datasets/cards-export-20261209/inventory.csv'
LIST_PAGES = {'evolution': '進化素材', 'fodder': '強化素材', 'skill': '技能提升技巧'}
LIMITED = re.compile(r'限定|活動|週年|周年|周歲|獎賞|獎勵|合作|聯動|紀念|禮|贈|登入|首次|通關|兌換|抽獎')
TAG_LIMIT = .65     # template match of the 使用中 / 代表 tag (a tagged portrait scores 0.77 to 1.0, an untagged one at most 0.38)
RETRY_WAITS = (3, 8, 20, 45)
SERIES_MANY = 3     # other owned cards of rarity 5 or more in the same series: a collection, not fodder


def name_key(text):
    return re.sub(r'[\s\u2027\u30fb\u00b7\-]+', '', text or '').casefold()


# ---------------------------------------------------------------- wiki (curl, cached, retried)

class Wiki:
    def __init__(self, cache, offline=False, run=subprocess.run, sleep=time.sleep):
        self.cache, self.offline, self.run, self.sleep = Path(cache), offline, run, sleep
        self.cache.mkdir(parents=True, exist_ok=True)
        self.errors = []

    def _get(self, params):
        url = API + '?' + urllib.parse.urlencode(params)
        last = ''
        for attempt in range(len(RETRY_WAITS) + 1):
            try:
                done = self.run(['curl', '-sS', '-m', '40', '-A', 'Mozilla/5.0', '-w', '\n%{http_code}', url], capture_output=True, timeout=60)
            except (OSError, subprocess.SubprocessError) as exc:
                last = f'curl failed: {exc}'
            else:
                body, _, code = done.stdout.decode('utf-8', 'replace').rpartition('\n')
                if code.strip() == '200' and body.strip():
                    return body
                last = f'HTTP {code.strip() or "?"}' + (' (rate limit)' if code.strip() == '429' else '') + ('' if body.strip() else ', empty answer')
            if attempt < len(RETRY_WAITS):
                self.sleep(RETRY_WAITS[attempt])
        raise OSError(f'{last} after {len(RETRY_WAITS) + 1} tries: {params.get("titles")}')

    def text(self, title):
        """Raw wikitext of a page (cached); None when the page does not exist. Raises OSError when the wiki cannot be read."""
        path = self.cache / (re.sub(r'[^\w\-]+', '_', title) + '.txt')
        if path.is_file():
            return path.read_text(encoding='utf-8') or None
        if self.offline:
            raise OSError(f'offline and {title} is not cached')
        body = self._get(dict(action='query', prop='revisions', rvprop='content', rvslots='main', titles=title, redirects=1, format='json'))
        try:
            page = next(iter(json.loads(body)['query']['pages'].values()))
        except (ValueError, KeyError, StopIteration) as exc:
            raise OSError(f'unreadable answer for {title}: {exc}') from exc
        text = '' if 'missing' in page else page['revisions'][0]['slots']['main']['*']
        path.write_text(text, encoding='utf-8')
        return text or None


def record(text):
    """{field: value} of a card record Template:<No.> (the `|key = value` lines)."""
    out = {}
    for m in re.finditer(r'^\|[ \t]*([A-Za-z0-9]+)[ \t]*=[ \t]*(.*?)[ \t]*$', text or '', re.M):
        out.setdefault(m[1], m[2])
    return out


def listed_ids(text):
    return {int(n) for n in re.findall(r'\{\{\s*(\d+)\s*[|}]', text or '')}


# ---------------------------------------------------------------- tag in a team

def tag_templates():
    return [cv2.imread(str(HERE / 'fixtures' / n), cv2.IMREAD_GRAYSCALE) for n in ('tag_use.png', 'tag_rep.png')]


def tag_score(crop, templates=None):
    """Best template match of the 使用中 / 代表 tag in the bottom band of a saved 116x116 portrait crop."""
    band = cv2.cvtColor(crop[80:116, :], cv2.COLOR_BGR2GRAY)
    return max(float(cv2.matchTemplate(band, t, cv2.TM_CCOEFF_NORMED).max()) for t in (templates or tag_templates()))


# ---------------------------------------------------------------- verdicts

def judge(row, rec, lists, tagged, owned_ids, rich_series, wiki_ok=True):
    """(verdict, [reasons]) for one candidate. rec = wiki record fields, lists = {kind: set of ids}."""
    reasons = []
    if not wiki_ok or not rec:
        return 'unknown', ['the wiki record could not be read']
    card_id = int(row['card_id']) if str(row.get('card_id') or '').isdigit() else None
    if card_id is None or int(re.sub(r'\D', '', rec.get('id', '') or '0') or 0) != card_id:
        return 'unknown', ['the card number does not match the wiki record']
    unknown, keep, notes = [], [], []
    if row['status'] != 'agreed' or not row.get('name'):
        unknown.append('identity pending in the scan (the number was read, the name was not confirmed)')
    elif name_key(rec.get('name')) != name_key(row['name']) and name_key(rec.get('name')).replace('·', '') != name_key(row['name']):
        unknown.append(f'scan name {row["name"]} differs from the wiki name {rec.get("name")}')
    if row.get('rarity') and rec.get('rare') and row['rarity'] != rec['rare'].strip():
        unknown.append(f'scan rarity {row["rarity"]} differs from the wiki rarity {rec["rare"].strip()}')
    if tagged:
        keep.append('has a 使用中/代表 tag in the scan: it is in a team')
    if card_id in lists['skill']:
        keep.append('listed on 技能提升技巧 (skill-up material)')
    if card_id in lists['evolution']:
        keep.append('listed on 進化素材 (evolution material)')
    source = (rec.get('source') or '').strip()
    if source and LIMITED.search(source):
        keep.append(f'source says limited / event / reward: {source[:60]}')
    evoto = re.sub(r'\D', '', (rec.get('evoto') or '').split(',')[0]) if rec.get('evoto') else ''
    if evoto:
        target = int(evoto)
        if target in owned_ids:
            keep.append(f'evolves into No. {target} which is owned (an evolution line the user keeps?)')
        elif target in lists['evolution'] or target in lists['skill']:
            unknown.append(f'evolves into No. {target}, which is itself listed as an evolution or skill material: ask')
        else:
            notes.append(f'can still be evolved into No. {target} (not owned, not a listed material)')
    if rec.get('series') and rec['series'].strip() in rich_series:
        unknown.append(f'series {rec["series"].strip()}: {rich_series[rec["series"].strip()]} other owned cards of rarity 5 or more (a collection?)')
    if keep:
        return 'keep', keep + unknown
    if unknown:
        return 'unknown', unknown
    reasons.append('rarity ' + (row.get('rarity') or rec.get('rare', '?').strip()) + ', not in a team, on none of the three material lists, no event source')
    reasons += notes
    if lists['fodder'] and card_id in lists['fodder']:
        reasons.append('listed on 強化素材: plain fodder')
    return 'safe', reasons


def build(rows, crops_dir, wiki, templates=None):
    """Candidates with their wiki record and tag. Returns (entries, lists, notes, pages_ok)."""
    lists, notes = {}, []
    for kind, title in LIST_PAGES.items():
        try:
            lists[kind] = listed_ids(wiki.text(title))
        except OSError as exc:
            lists[kind] = set()
            notes.append(f'page {title} could not be read ({exc}): every card is `unknown`')
    pages_ok = all(lists.values())
    recs = {}

    def fetch(card_id):
        if card_id not in recs:
            try:
                text = wiki.text(f'Template:{card_id:03d}')   # the wiki names the records below 100 with three digits (Template:056)
                recs[card_id] = record(text) if text else None
            except OSError as exc:
                recs[card_id] = None
                notes.append(f'No. {card_id}: {exc}')
        return recs[card_id]

    entries, unrated, rated_low = [], [], []
    for r in rows:
        number = int(r['card_id']) if str(r.get('card_id') or '').isdigit() else None
        low = r.get('rarity') in ('1', '2', '3')
        rec = fetch(number) if number and (low or not r.get('rarity')) else None   # only the candidates and the rows without a rarity are looked up
        if not r.get('rarity'):
            unrated.append(r)
            if rec and rec.get('rare', '').strip() in ('1', '2', '3'):
                rated_low.append(r)
        if low or (not r.get('rarity') and rec and rec.get('rare', '').strip() in ('1', '2', '3')):
            crop = cv2.imread(str(Path(crops_dir) / r['crop'])) if r.get('crop') else None
            score = None if crop is None else tag_score(crop, templates)
            entries.append(dict(row=r, rec=rec, tagged=None if score is None else score >= TAG_LIMIT, tag_score=None if score is None else round(score, 2)))
    if unrated:
        notes.append(f'{len(unrated)} rows have no rarity in the scan (identity pending). The wiki rarity of their card number was read: '
                     + (f'{len(rated_low)} are rarity 1 to 3 and are listed (always `unknown`); the others' if rated_low else 'none is rarity 1 to 3; they')
                     + ' are higher or unreadable and are not candidates')
    return entries, lists, notes, pages_ok


# The series count needs the series of the owned high-rarity cards: read it from their wiki records (cached) once.
def series_counts(rows, series_cache, series_wanted):
    """{series: n} for the wanted series that have at least SERIES_MANY other owned cards of rarity 5 or more. The series of the
    owned cards come from local wiki card records (team-analysis/cache/card_<No.>.json): no extra wiki request."""
    counts = {s: 0 for s in series_wanted}
    if not series_wanted or not series_cache or not Path(series_cache).is_dir():
        return {}
    for r in rows:
        if r.get('rarity') in ('5', '6', '7', '8') and str(r.get('card_id') or '').isdigit():
            path = Path(series_cache) / f'card_{int(r["card_id"])}.json'
            try:
                s = (json.loads(path.read_text(encoding='utf-8')).get('series') or '').strip()
            except (OSError, ValueError):
                continue
            if s in counts:
                counts[s] += 1
    return {s: n for s, n in counts.items() if n >= SERIES_MANY}


def make_report(inventory, crops_dir, wiki, templates=None, series_cache=None):
    rows = list(csv.DictReader(Path(inventory).open(encoding='utf-8-sig', newline='')))
    entries, lists, notes, pages_ok = build(rows, crops_dir, wiki, templates)
    wanted = {(e['rec'] or {}).get('series', '').strip() for e in entries} - {''}
    rich = series_counts(rows, series_cache, wanted)
    owned = {int(r['card_id']) for r in rows if str(r.get('card_id') or '').isdigit()}
    for e in entries:
        e['verdict'], e['reasons'] = judge(e['row'], e['rec'], lists, e['tagged'], owned, rich, wiki_ok=pages_ok and e['rec'] is not None)
        if e['tagged'] is None and e['verdict'] != 'keep':
            e['verdict'], e['reasons'] = 'unknown', ['the saved portrait crop is missing: team tag not checked'] + e['reasons']
    return rows, entries, lists, notes


def table(entries, verdict):
    lines = ['| slot | No. | name | Lv | rarity | attribute / race | copies in scan | wiki facts | reason |', '|---|---|---|---|---|---|---|---|---|']
    for e in sorted((e for e in entries if e['verdict'] == verdict), key=lambda e: int(e['row']['slot'])):
        r, rec = e['row'], e['rec'] or {}
        stage = re.sub(r'<[^>]+>|\[|\]', ' ', rec['stage']).strip()[:40] if rec.get('stage') else ''   # outside the f-string: Python 3.10 refuses a backslash in it (review 64)
        facts = '; '.join(x for x in (f'series {rec["series"].strip()}' if rec.get('series') else '', f'skill {rec["skill"].strip()}' if rec.get('skill') else '',
                                      f'sell {rec["sell"].strip()}' if rec.get('sell') else '', f'source={rec.get("source", "").strip()}', f'newbie={rec.get("newbie", "").strip()}' if rec.get('newbie', '').strip() not in ('', '0') else '', f'stage {stage}' if stage else '') if x)
        lines.append(f'| {r["slot"]} | {r["card_id"] or "?"} | {r["name"] or "(pending)"} | {r["level"]} | {r["rarity"] or "wiki " + rec.get("rare", "?").strip()} | '
                     f'{r["attribute"]} / {r["race"]} | {e["copies"]} | {facts} | {"; ".join(e["reasons"])} |')
    return lines


def render(inventory, rows, entries, lists, notes, when):
    counts = {}
    for e in entries:
        counts[e['verdict']] = counts.get(e['verdict'], 0) + 1
        e['copies'] = sum(1 for r in rows if r['card_id'] and r['card_id'] == e['row']['card_id'])
    out = ['# Dismantle candidates (information only, rarity 1 to 3)', '',
           f'Made {when} from `{inventory}` ({len(rows)} rows) by `dismantle_candidates.py`. Nothing was changed, sold or dismantled; no phone was used.', '',
           f'**Result: {len(entries)} candidates: {counts.get("safe", 0)} safe, {counts.get("keep", 0)} keep, {counts.get("unknown", 0)} unknown.**', '',
           '## Read this first', '',
           '- The scan is **older than the phone**: since 2026-12-09 about 10 cards were summoned, 2 or more were dismantled and about 39 were moved to the material backpack. A slot number here is not a position on the phone now; a card in this list may be gone.',
           '- The scan does **not know favourite marks or locks**. A favourite card is hidden by 分解封印卡; check on the phone.',
           '- "Team" means a 使用中 or 代表 tag on the saved portrait of the scan (cards of the saved teams). A team made after the scan is not known.',
           '- "No other use found" covers only: the wiki record of the card (evo, evoto, source, series) and the wiki pages 進化素材, 強化素材 and 技能提升技巧. A use that no page lists is not found: the evolution recipes of OTHER cards (a card that is a material in the evolution of another card) are not searched. A duplicate is no permission to remove a card.',
           '- Approval for the exact cards is still needed (AGENTS.md, tos-backpack safety card); this table is not an approval and the user presses every final confirm.', '']
    out += [f'- Lists read: ' + ', '.join(f'{LIST_PAGES[k]} {len(v)} cards' for k, v in lists.items())] + [''] + [f'- Note: {n}' for n in notes] + ['']
    for verdict, title in (('safe', 'Safe (no other use found)'), ('keep', 'Keep (another use or in a team)'), ('unknown', 'Unknown (ask or check)')):
        out += [f'## {title}: {counts.get(verdict, 0)}', ''] + (table(entries, verdict) if counts.get(verdict) else ['(none)']) + ['']
    return '\n'.join(out)


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8', errors='replace')
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--inventory', type=Path, default=DEFAULT_INVENTORY)
    p.add_argument('--crops-from', type=Path, help='Directory with crops/ (default: the folder of the inventory CSV).')
    p.add_argument('--cache', type=Path, required=True, help='Directory for the raw wiki texts (created).')
    p.add_argument('--out', type=Path, required=True, help='Markdown file to write (an existing file is copied to .bak.YYYYMMDD-HHMMSS first).')
    p.add_argument('--series-cache', type=Path, help='Local wiki card records card_<No.>.json (series of the owned cards); default: phone/screenshots/arena-task/team-analysis/cache of the repository if present.')
    p.add_argument('--offline', action='store_true', help='Use only cached wiki texts.')
    a = p.parse_args(argv)
    wiki = Wiki(a.cache, offline=a.offline)
    try:
        default_series = Path(r'C:\Projects\autospinner\phone\screenshots\arena-task\team-analysis\cache')
        rows, entries, lists, notes = make_report(a.inventory, a.crops_from or a.inventory.parent, wiki, series_cache=a.series_cache or default_series)
    except (OSError, ValueError) as exc:
        print(f'STOPPED: {exc}', file=sys.stderr)
        if not a.inventory.is_file():   # review 64: a worktree has no local data
            print('Hint: the default inventory is under phone/datasets of this checkout; in a worktree pass --inventory with the path in the main folder.', file=sys.stderr)
        return 2
    text = render(a.inventory, rows, entries, lists, notes, datetime.now().astimezone().isoformat(timespec='minutes'))
    if a.out.exists():
        backup = a.out.with_name(a.out.name + f'.bak.{datetime.now():%Y%m%d-%H%M%S}')
        backup.write_bytes(a.out.read_bytes())
        print(f'previous file kept as {backup}')
    a.out.write_text(text + '\n', encoding='utf-8')
    print(f'wrote {a.out}: ' + ', '.join(f'{v} {sum(1 for e in entries if e["verdict"] == v)}' for v in ('safe', 'keep', 'unknown')))
    return 0


if __name__ == '__main__':
    sys.exit(main())
