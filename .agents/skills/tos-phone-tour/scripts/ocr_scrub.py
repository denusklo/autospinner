"""Privacy scrub of the OCR test fixture (work order 100, issue #62). No device, no model.

fixtures/ocr-cache.json holds RapidOCR output of recorded screens. The cache KEY is a hash of the image pixels
and the call options (ocr_cache._key), never of the recognised text, so a replaced text keeps its key valid.
Some recorded screens show data of a person: the helper dialog (name, level and game account ID of the OTHER
player) and the top bar (own player name and coin balance). This module replaces those texts by placeholders
of the same shape (an ID and a balance keep their length and separators; a name becomes `Player` and 3 hex digits). It holds no real value: it works by shape and position only.

    python ocr_scrub.py --check     # exit 1 and a count per kind when the fixture still holds such a text
    python ocr_scrub.py --apply     # rewrite the fixture (same JSON format as ocr_cache._save)

ocr_cache._save calls scrub_cache() before it writes, so `ocr_cache.py --regenerate` cannot bring the values back.
"""
import hashlib
import json
import re
import sys
from pathlib import Path

FIXTURE = Path(__file__).resolve().parent / 'fixtures' / 'ocr-cache.json'
META_KEY = '__meta__'
DIGITS = '1234567890'                 # placeholder digits: 1234567890123... (a "placeholder shape": the privacy test accepts it)
GUILD_BAND = (690, 740)                                # helper list: the guild chip of a row starts in this x band, 100-150 px under the relation text
GUILD_KEEP = re.compile(r'^World ?Guild$', re.I)      # the game's own label for a player without a guild
PLACEHOLDER_NAME = re.compile(r'^(Player|Guild)[0-9a-f]{0,3}$')   # as make_entry_fixtures.py (work order 95): Player + 3 hex digits of a hash of the name
UID_RE = re.compile(r'(UID\s*[:：]?\s*)(\d{6,})', re.I)
RELATION_RE = re.compile(r'^(朋友|公會成員|公会成员|好友)\s*L[vV]\.?\s*\d+$')   # helper list: relation and level of the owner (right side of a row)
NAME_BAND = (240, 330)                                 # helper list: the owner name starts in this x band, 0-100 px under the relation text
LEVEL_RE = re.compile(r'^Lv\.?\s*\d+$', re.I)
LEVEL_UP_RE = re.compile(r'(等級提升到\s*L[vV]\.?\s*)(\d+)')   # the level-up dialog: the own player level (work order 115, review 100 round 3)
BALANCE_RE = re.compile(r'^\d{1,3}(,\d{3}){2,}$')      # 8 or more digits in comma groups
STAMINA_RE = re.compile(r'^\d{1,5}\s*/\s*[1-9]\d{0,4}$')   # current/max stamina: the text right before the BATTLE button
SORT_LABEL = '入手時間'                                  # backpack sort bar label; the soul count follows it
TOP_BAR_Y = 100                                        # a top-bar text starts above this row of the 1080x2340 frame


def placeholder_digits(n):
    return (DIGITS * (n // len(DIGITS) + 1))[:n]


_SOURCES = {}   # placeholder -> the text it replaced in this process (work order 100 round 2: two names must never share a placeholder)


def placeholder_name(name, own=False, prefix='Player'):
    """The own player name becomes `Player`. The name of another player becomes `Player` and 3 hex digits of the MD5 of the name:
    one name is one placeholder on every screen (the helper tool matches the rows of two pages by name), different names differ.
    Raises ValueError when a second, different text gets a placeholder that another text already has (3 hex digits: possible after a regeneration).
    LIMIT: the registry lives in one process. `ocr_cache.regenerate` runs every source test file in its own process, and each one loads a file in which the earlier
    names are already placeholders, so two names from DIFFERENT test files that share 3 hex digits are not detected. Use a longer hash at the next regeneration."""
    placeholder = prefix if own else prefix + hashlib.md5(name.encode('utf-8')).hexdigest()[:3]
    if not own and _SOURCES.setdefault(placeholder, name) != name:
        raise ValueError(f'placeholder collision: two different texts map to {placeholder}; change the hash length in ocr_scrub.placeholder_name')
    return placeholder


def is_placeholder_name(text):
    return bool(PLACEHOLDER_NAME.match(text))


def is_placeholder_digits(text):
    """True for 1234567890123... (any length) and for one repeated digit (3 or more digits)."""
    digits = re.sub(r'\D', '', text)
    return bool(digits) and (digits == placeholder_digits(len(digits)) or (len(digits) >= 3 and len(set(digits)) == 1))


def _digits_to_placeholder(text):
    count = sum(c.isdigit() for c in text)
    fill = iter(placeholder_digits(count))
    return ''.join(next(fill) if c.isdigit() else c for c in text)


def _items(result):
    """The [box, text, score] items of one RapidOCR result (None, a number list or other shapes are skipped)."""
    if not isinstance(result, list):
        return []
    return [i for i, e in enumerate(result) if isinstance(e, list) and len(e) >= 2 and isinstance(e[1], str)
            and isinstance(e[0], list) and e[0] and isinstance(e[0][0], list) and len(e[0][0]) == 2]


def _y(element):
    return element[0][0][1]


def _x(element):
    return element[0][0][0]


def _top_bar_anchor(result, idx, i, height, scale):
    """(is_top_bar, named) for the coin text at index I of one result (work order 115, review 100 round 3: the anchor rule was wide: any comma number of 8 or more digits near the top was a coin text).
    A TOP BAR is recognised by its layout, which no other screen has: the coin text comes right AFTER the own player name (a text without digits, at the left, on the top line: NAMED, the full frame
    and the half-scale frame), or it is the FIRST text of a header crop with the Magic Stone count (1 to 3 digits) 1.4 to 3 heights under it at the same x. The level and the percentage at the left
    are scrubbed only for a NAMED top bar (a header crop has none). LIMIT: a crop whose first text is a big comma number with a small number right under it looks like a header crop; its small
    number is scrubbed (a false positive in a test fixture, never a missed private value)."""
    prev = result[i - 1] if i >= 1 and (i - 1) in set(idx) else None
    named = bool(prev) and not re.search(r'\d', prev[1]) and _x(prev) < _x(result[i]) and _y(prev) < TOP_BAR_Y + 30 and 1 <= len(prev[1].strip()) <= 12
    stones = any(1.4 * height <= _y(result[j]) - _y(result[i]) <= 3.0 * height and abs(_x(result[j]) - _x(result[i])) <= 100 * scale and re.fullmatch(r'\d{1,3}', result[j][1].strip())
                 for j in idx if j != i)
    return named or (i == idx[0] and stones), named


def find_kinds(result):
    """Return [(index, kind)] of the texts of ONE result that must be replaced. Kinds: uid, uid-name, balance, stamina, souls, stones, level, level-up, exp, own-name, helper-name, guild-name."""
    found, idx = [], _items(result)
    index_set = set(idx)
    for i in idx:
        text = result[i][1]
        m = UID_RE.search(text)
        if m and not is_placeholder_digits(m.group(2)):
            found.append((i, 'uid'))
        if m and i >= 2 and (i - 1) in index_set and (i - 2) in index_set and LEVEL_RE.match(result[i - 1][1].strip()):
            name = result[i - 2][1]       # the helper dialog reads: owner name, Lv.N, UID:N
            if not is_placeholder_name(name):
                found.append((i - 2, 'uid-name'))
        if BALANCE_RE.match(text) and _y(result[i]) < TOP_BAR_Y and not text.endswith('000') and not is_placeholder_digits(text):
            found.append((i, 'balance'))
            # the top bar reads: own player name (before the balance, left of it), balance
            if i >= 1 and (i - 1) in index_set:
                before = result[i - 1][1]
                if len(before) >= 2 and not re.search(r'[\d/%:+]', before) and _y(result[i - 1]) < TOP_BAR_Y and _x(result[i - 1]) < _x(result[i]) \
                        and not is_placeholder_name(before):
                    found.append((i - 1, 'own-name'))
    # helper list (title 選友): every text in the guild-chip column below the title bar, also of a row whose relation text is scrolled off
    if any(result[i][1].strip() == '選友' for i in idx):
        found.extend((j, 'guild-name') for j in idx if GUILD_BAND[0] <= _x(result[j]) <= GUILD_BAND[1] and 150 < _y(result[j]) < 2150
                     and not GUILD_KEEP.match(result[j][1].strip()) and not is_placeholder_name(result[j][1])
                     and not RELATION_RE.match(result[j][1].strip()) and result[j][1].strip() != '官方友')
    # helper dialog: the line after the UID is the guild or a title (a rank title too: with name and level it narrows the search)
    for i in idx:
        if UID_RE.search(result[i][1]) and i + 1 < len(result) and (i + 1) in index_set:
            nxt = result[i + 1][1].strip()
            if nxt and not is_placeholder_name(nxt) and nxt != '個人紀錄':
                found.append((i + 1, 'guild-name'))
    # footer: stamina (cur/max) is the text right before the BATTLE button
    for i in idx:
        if STAMINA_RE.match(result[i][1].strip()) and i + 1 < len(result) and (i + 1) in index_set \
                and result[i + 1][1].strip().upper() == 'BATTLE' and not is_placeholder_digits(result[i][1]):
            found.append((i, 'stamina'))
    # backpack: the sort bar reads `入手時間 <soul count> <used/capacity>`; the soul count is the number between the two
    for i in idx:
        if result[i][1].strip() == SORT_LABEL and i + 2 < len(result) and (i + 1) in index_set and (i + 2) in index_set \
                and re.fullmatch(r'\d{1,3}(,\d{3})*', result[i + 1][1].strip()) and re.fullmatch(r'\d+\s*/\s*\d+', result[i + 2][1].strip()) \
                and not is_placeholder_digits(result[i + 1][1]):
            found.append((i + 1, 'souls'))
    # top bar: the Magic Stone count (1 to 3 digits). Three layouts: right before the + button (full frame, x > 600; header crop, x about 150);
    # or, on a screen without that button text (arena result), the number right after the own name at the top right
    for i in idx:
        text = result[i][1].strip()
        if not re.fullmatch(r'\d{1,3}', text) or _y(result[i]) >= TOP_BAR_Y + 20 or is_placeholder_digits(text):
            continue
        before_plus = i + 1 in index_set and result[i + 1][1].strip() == '+' and _y(result[i]) < TOP_BAR_Y
        after_name = i == 1 and 700 < _x(result[i]) < 900 and 0 in index_set and not re.search(r'\d', result[0][1]) and _y(result[0]) < TOP_BAR_Y
        if before_plus or after_name:
            found.append((i, 'stones'))
    # city / backpack / stage-list top bar, header crops, half-scale frames (work order 100 round 3): under the coin text of the top bar sit the
    # Magic Stone count (a number 1.4 to 3 text heights lower, same x), and, at the left, the own player level and its percentage.
    # The anchor is the coin text itself (comma number, y < 130), so a number under a big amount in a stage list is never touched.
    # Work order 115 (review 100 round 3): the anchor must also be a TOP BAR (`_top_bar_anchor`), not any 8+ digit number near the top of a crop.
    for i in idx:
        text = result[i][1].strip()
        if not BALANCE_RE.match(text) or _y(result[i]) >= TOP_BAR_Y + 30:
            continue
        height = max(1.0, result[i][0][2][1] - result[i][0][0][1])
        scale = height / 35.0
        top_bar, named = _top_bar_anchor(result, idx, i, height, scale)
        if not top_bar:
            continue
        for j in idx:
            if j == i:
                continue
            other = result[j][1].strip()
            dy = _y(result[j]) - _y(result[i])
            if 1.4 * height <= dy <= 3.0 * height and abs(_x(result[j]) - _x(result[i])) <= 100 * scale and re.fullmatch(r'\d{1,3}', other) \
                    and not is_placeholder_digits(other):
                found.append((j, 'stones'))
            if named and 100 * scale <= _y(result[j]) <= 200 * scale:
                if _x(result[j]) <= 140 * scale and re.fullmatch(r'[1-9]\d\d', other) and not is_placeholder_digits(other):
                    found.append((j, 'level'))
                if _x(result[j]) <= 340 * scale and re.fullmatch(r'\d{1,3}%', other) and not is_placeholder_digits(other):
                    found.append((j, 'exp'))
    # the level-up dialog repeats the own player level (`等級提升到 Lv.N`): the number is the level of the account (work order 115, review 100 round 3)
    for i in idx:
        m = LEVEL_UP_RE.search(result[i][1])
        if m and not is_placeholder_digits(m.group(2)):
            found.append((i, 'level-up'))
    # helper list rows (朋友 / 公會成員 + Lv): the owner name is the left-band text just under the relation text; an
    # official helper row has no such relation text and its name is a card name (game content), so it stays
    for i in idx:
        if RELATION_RE.match(result[i][1].strip()):
            below = [j for j in idx if j != i and NAME_BAND[0] <= _x(result[j]) <= NAME_BAND[1]
                     and 0 <= _y(result[j]) - _y(result[i]) <= 100 and not is_placeholder_name(result[j][1])]
            if below:
                found.append((min(below, key=lambda j: _y(result[j]) - _y(result[i])), 'helper-name'))
            chips = [j for j in idx if GUILD_BAND[0] <= _x(result[j]) <= GUILD_BAND[1] and 100 <= _y(result[j]) - _y(result[i]) <= 150
                     and not GUILD_KEEP.match(result[j][1].strip()) and not is_placeholder_name(result[j][1])]
            found.extend((j, 'guild-name') for j in chips)
    # the top bar of a screen without a coin balance in the list: the name sits at x 160-200, y 50-90 (a screen title sits at y 30-40),
    # and the next text is the Magic Stone count (1 to 3 digits) at the top right
    if idx and not any(k == 'own-name' for _, k in found):
        first = result[idx[0]]
        if idx[0] == 0 and len(idx) > 1 and 50 < _y(first) < TOP_BAR_Y and 160 < _x(first) < 200 and 2 <= len(first[1]) <= 12 \
                and not re.search(r'[\d/%:+]', first[1]) and re.fullmatch(r'\d{1,3}|\+', result[1][1].strip() if isinstance(result[1][1], str) else '') \
                and _y(result[1]) < TOP_BAR_Y and _x(result[1]) > 600 and not is_placeholder_name(first[1]):
            found.append((0, 'own-name'))
    return sorted(set(found))


def scrub_result(result):
    """Return (new_result, kinds) where kinds is a list of the kinds replaced (new_result is the SAME list, changed in place)."""
    kinds = find_kinds(result)
    for i, kind in kinds:
        text = result[i][1]
        if kind == 'uid':
            result[i][1] = UID_RE.sub(lambda m: m.group(1) + placeholder_digits(len(m.group(2))), text)
        elif kind == 'level-up':
            result[i][1] = LEVEL_UP_RE.sub(lambda m: m.group(1) + placeholder_digits(len(m.group(2))), text)
        elif kind in ('balance', 'stamina', 'souls', 'stones', 'level', 'exp'):
            result[i][1] = _digits_to_placeholder(text)
        else:
            result[i][1] = placeholder_name(text, own=(kind == 'own-name'), prefix='Guild' if kind == 'guild-name' else 'Player')
    return result, [k for _, k in kinds]


def scrub_cache(cache):
    """Scrub every entry in place. Returns {kind: count} of what was replaced."""
    counts = {}
    for key, value in cache.items():
        if key == META_KEY:
            continue
        _, kinds = scrub_result(value)
        for kind in kinds:
            counts[kind] = counts.get(kind, 0) + 1
    return counts


def pending_kinds(cache):
    """{kind: count} of what scrub_cache would still replace, without changing anything."""
    counts = {}
    for key, value in cache.items():
        if key != META_KEY:
            for _, kind in find_kinds(value):
                counts[kind] = counts.get(kind, 0) + 1
    return counts


def dump(cache):
    return json.dumps(cache, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1 or argv[0] not in ('--check', '--apply'):
        print(__doc__)
        return 2
    cache = json.loads(FIXTURE.read_text(encoding='utf-8'))
    if argv[0] == '--check':
        counts = pending_kinds(cache)
        print('PENDING ' + (', '.join(f'{k}={n}' for k, n in sorted(counts.items())) or 'none'))
        return 1 if counts else 0
    counts = scrub_cache(cache)
    FIXTURE.write_text(dump(cache), encoding='utf-8')
    print('SCRUBBED ' + (', '.join(f'{k}={n}' for k, n in sorted(counts.items())) or 'nothing'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
