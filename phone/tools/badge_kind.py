"""The kind `race_badge` (enhanced race rune, the eye badge) on the Python side (work order 85). No device access.

The ONE reader of the kind is phone/badge-runes.js; the rule that says what the tools do with it is DATA in phone/tools/known-kinds.json (with its
source in docs/game/rune-states.md). autospin.js applies both and prints the result in its log:

  [TOS] BADGE_CELLS=x,y:l ...      cells that carry the badge and whose base colour was read with confidence (the cell is a plain rune of that colour)
  [TOS] BADGE_REFUSED=x,y:A/B (why); ...   badges whose colour is not confident (named with the two candidate colours), or with another mark on the cell
  [TOS] BADGE_UNSURE=x,y:A/B (why) ...   badge picture present, colour not sure, the old plain reading stays (a skull or a spill dirties the vote)
  [TOS] BADGE_READ=x,y:l:share:second:pixels:distance:emblem ...   every badge cell with the numbers of the reading and the emblem (eye, butterfly, other)

This module parses these lines for the gates (special_cells.py, turn.py, status.py) and loads the policy. It reads no pixels itself, so a gate and the
solver can never decide differently.
"""
from collections import namedtuple
import json
import os
import re
from pathlib import Path

KINDS_FILE = Path(__file__).resolve().with_name('known-kinds.json')
NAME = 'race_badge'
WORD = dict(w='Water', f='Fire', g='Wood', l='Light', d='Dark', h='Heart')
LETTER = {v: k for k, v in WORD.items()}

# accepted {(x, y): letter}; refused {(x, y): (candidates 'Water/Dark', why)}; detail {(x, y): (letter, share, second, pixels, distance, emblem)}
Badges = namedtuple('Badges', 'accepted refused detail unsure', defaults=({},))   # unsure {(x, y): (candidates, why)}: the badge picture is there, the colour is not sure, the old reading of the cell stays
NONE = Badges({}, {}, {}, {})


def policy(path=None):
    """The rule of the kind race_badge (a dict of known-kinds.json): accept, user_answer_needed, handling, source, status_word ..."""
    data = json.loads(Path(path or os.environ.get('TOS_KNOWN_KINDS') or KINDS_FILE).read_text(encoding='utf-8'))   # the same override as phone/badge-runes.js (tests of the policy)
    return data['kinds'][NAME]


def parse(text):
    """Badges of the log text of autospin.js (an empty Badges when the log names none)."""
    accepted, refused, detail = {}, {}, {}
    m = re.search(r'^\[TOS\] BADGE_CELLS=(.*?) \(kind', text or '', re.M)
    for entry in (m[1].split() if m else []):
        cell, letter = entry.split(':')
        x, y = map(int, cell.split(','))
        accepted[(x, y)] = letter
    m = re.search(r'^\[TOS\] BADGE_REFUSED=(.*)$', text or '', re.M)
    for part in (m[1].split('; ') if m else []):
        found = re.fullmatch(r'(\d),(\d):([A-Za-z/?]+) \((.*)\)', part.strip())
        if found:
            refused[(int(found[1]), int(found[2]))] = (found[3], found[4])
    unsure = {}
    m = re.search(r'^\[TOS\] BADGE_UNSURE=(.*) \(the old reading', text or '', re.M)
    for part in (m[1].split('; ') if m else []):
        found = re.fullmatch(r'(\d),(\d):([A-Za-z/?]+) \((.*)\)', part.strip())
        if found:
            unsure[(int(found[1]), int(found[2]))] = (found[3], found[4])
    m = re.search(r'^\[TOS\] BADGE_READ=(.*?) \(x,y', text or '', re.M)
    for entry in (m[1].split() if m else []):
        cell, letter, share, second, pixels, distance, emblem = entry.split(':')
        x, y = map(int, cell.split(','))
        detail[(x, y)] = (letter, float(share), float(second), int(pixels), float(distance), emblem)
    return Badges(accepted, refused, detail, unsure)


def cells_text(cells):
    return ' '.join(f'{x},{y}' for x, y in sorted(cells, key=lambda c: (c[1], c[0])))


def status_words(badges):
    """The tokens of the STATUS line `board=special:...` (the existing style: `badge:30` for many cells, else `badge@c,r`; a refused badge is `badge?@c,r`)."""
    word = policy()['status_word']
    out = []
    order = lambda c: (c[1], c[0])   # noqa: E731
    if badges.accepted:
        if len(badges.accepted) > 6:
            out.append(f'{word}:{len(badges.accepted)}')
        else:
            out += [f'{word}@{x},{y}' for x, y in sorted(badges.accepted, key=order)]
    out += [f'{word}?@{x},{y}' for x, y in sorted(set(badges.refused) | set(badges.unsure), key=order)]
    return out


def source_text():
    return ' '.join(policy()['source'])
