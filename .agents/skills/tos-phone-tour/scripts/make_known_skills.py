"""Build `stage_skills.json`, the seed of known skill texts of stage_info.py (work order 92), from the hand readings and the glossary.

  python make_known_skills.py HAND.md [HAND2.md ...] [--glossary docs/game/enemy-skills.md] [--out stage_skills.json]

A hand reading names a skill as `【title】「text」` (the operator read the text on the phone, frame by frame). The glossary quotes the same way with the
frame as evidence. Entries are kept in the order of the files; an entry with the same title and text is added once. Bullets and arrows of the original
(• ⇒) are kept when the file has them. This script reads files only.
"""
import argparse
import json
from pathlib import Path
import re
import sys

from stage_reader import norm

TITLE = re.compile(r'【([^】\n]{1,40})】\s*(?:\([^)\n]{0,20}\)\s*)?(?=「)')


def balanced(text, start):
    """The text of the quote that opens at text[start] == 「 (nested 「」 pairs are part of it), or None."""
    depth = 0
    for i in range(start, min(len(text), start + 900)):
        if text[i] == '「':
            depth += 1
        elif text[i] == '」':
            depth -= 1
            if depth == 0:
                return text[start + 1:i]
        elif text[i] == chr(10):
            return None
    return None


def extract(path, label):
    text = Path(path).read_text(encoding='utf-8')
    out = []
    for m in TITLE.finditer(text):
        body = balanced(text, m.end())
        if not body or len(body.strip()) < 4 or '…' in body:
            continue
        out.append(dict(title=f'【{m[1].strip()}】', text=body.strip(), source=f'{label}'))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('hand', nargs='+')
    ap.add_argument('--glossary')
    ap.add_argument('--out', default=str(Path(__file__).with_name('stage_skills.json')))
    a = ap.parse_args(argv)
    entries = []
    for h in a.hand:
        entries += extract(h, 'hand:' + Path(h).parent.name + '/' + Path(h).name)
    if a.glossary:
        entries += extract(a.glossary, 'glossary:' + Path(a.glossary).name)
    seen, out = set(), []
    for e in entries:
        key = (re.sub(r'\s+', '', e['title']), norm(e['text']))
        if key not in seen:
            seen.add(key)
            out.append(e)
    Path(a.out).write_text(json.dumps(out, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(f'{len(out)} known skills -> {a.out}')
    return 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.exit(main())
