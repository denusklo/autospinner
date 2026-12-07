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
