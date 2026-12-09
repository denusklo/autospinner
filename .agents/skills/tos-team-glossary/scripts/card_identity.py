"""Shared identity rules and storage for the card scan and the wiki cache."""
import os
from pathlib import Path
import re
import sys
import tempfile
import unicodedata

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / '.agents/skills/tos-phone-tour/scripts'))
from ocr import CONVERTER

RACES = ('人類', '獸類', '妖精類', '龍類', '神族', '魔族', '機械族', '強化素材', '進化素材')


def name_key(name):
    return re.sub(r'[\s・·‧]+', '', CONVERTER.convert(unicodedata.normalize('NFKC', name))).casefold()


def known_name(name):
    return name_key(name or '') not in ('', 'unknown')


def identified(row):
    return row['status'] in ('agreed', 'answered') and known_name(row['name'])


def close_name(observed, official):
    if not all(map(known_name, (observed, official))):
        return False
    a, b = map(name_key, (observed, official))
    if a == b:
        return True
    # Keep form numbers and symbols. Allow one edit per four official characters, at most two.
    limit = min(2, len(b) // 4)
    def form_marks(name):
        # Keep numeral tokens separate before NFKC turns e.g. Ⅱ into two Latin letters.
        marked = re.sub(r'([\u2160-\u2188]+)', r' \1 ', name)
        text = unicodedata.normalize('NFKC', marked).casefold()
        # A Latin prefix can touch a numeral suffix, as in MKII.
        return re.findall(r'\d+|[ivxlcdm]+(?![a-z])|[^\w\s・·‧]', text)
    if not limit or abs(len(a) - len(b)) > limit or form_marks(observed) != form_marks(official):
        return False
    previous = list(range(len(b) + 1))
    for i, left in enumerate(a, 1):
        row = [i]
        for j, right in enumerate(b, 1):
            row.append(min(previous[j] + 1, row[-1] + 1, previous[j-1] + (left != right)))
        previous = row
    return previous[-1] <= limit


FUZZY_MIN = .5
RULE_NUMBER_ATTRIBUTES = 'number and attributes'   # the name is unreadable (chat banner); number, attribute and race agree
RULE_CHARACTER = 'character name (title differs)'  # the character after the dot agrees, the title differs (skin or other title)
RULE_SKIN = 'skin'                                 # the OCR name is a skin or other title listed by the wiki entry
RULE_RANK = {'number only': 0, RULE_NUMBER_ATTRIBUTES: 1, RULE_CHARACTER: 2, 'fuzzy name': 3, RULE_SKIN: 4, 'exact': 5}  # weakest first
CHARACTER_MIN = .6        # similarity of the character parts
CONTAIN_MIN = 3           # a character name inside a longer one counts only with at least 3 characters


def name_match(observed, official):
    """(rule, similarity) of an OCR name against the wiki name, or None for a clear mismatch.

    The card number is the identity, so the name is only a cross-check: traditional/simplified and
    full/half width are normalised (name_key), spaces and dots ignored, missing or wrong characters
    allowed. Accepted: equal ('exact'), similarity >= FUZZY_MIN, or the OCR name is a subsequence of the
    wiki name with at least half of its characters ('fuzzy name'). No readable OCR name at all gives
    'number only'. A readable name that is clearly different returns None (a contradiction)."""
    from difflib import SequenceMatcher
    if not known_name(official):
        return None
    if not known_name(observed):
        return 'number only', 0.0
    a, b = name_key(observed), name_key(official)
    if a == b:
        return 'exact', 1.0
    ratio = SequenceMatcher(None, a, b, autojunk=False).ratio()
    it = iter(b)
    subsequence = all(ch in it for ch in a) and len(a) * 2 >= len(b)
    if ratio >= FUZZY_MIN or subsequence:
        return 'fuzzy name', round(max(ratio, FUZZY_MIN if subsequence else 0), 3)
    return None


def split_title(name):
    """(title, character) of a card name: the part after the last dot is the character, the rest the title."""
    text = unicodedata.normalize('NFKC', name or '').replace('•', '・').replace('·', '・').replace('‧', '・')
    title, _, character = text.rpartition('・')
    return title.strip(), character.strip()


def character_match(observed, official):
    """(rule, similarity) when the character names agree although the titles differ, else None.

    A card can show another title than the wiki (a skin 造型 or another title) while the character after
    the last dot is the same. Both character parts need at least 2 characters (same normalisation as
    name_key) and similarity >= CHARACTER_MIN. One part inside a longer one (a different person can share
    a short name part, e.g. 瓦利 in 諾瓦利斯) counts only when the shorter part has CONTAIN_MIN characters.
    The similarity is the real ratio."""
    from difflib import SequenceMatcher
    if not all(map(known_name, (observed, official))):
        return None
    (ot, oc), (wt, wc) = split_title(observed), split_title(official)
    a, b = name_key(oc), name_key(wc)
    if len(a) < 2 or len(b) < 2:
        return None
    ratio = SequenceMatcher(None, a, b, autojunk=False).ratio()
    inside = a != b and (a in b or b in a)
    if inside and min(len(a), len(b)) < CONTAIN_MIN:
        return None
    if ratio >= CHARACTER_MIN or inside:
        return RULE_CHARACTER, round(ratio, 3)
    return None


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
            os.link(temp, path)
    finally:
        temp.unlink(missing_ok=True)
