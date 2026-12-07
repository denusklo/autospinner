"""Offline checks of the agent-facing markdown: skills and docs/game. No device access.

Replaces prose that only restated or promised these facts: every relative link and
anchor resolves, and every script path named in backticks exists.
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
SCRIPTS = Path(__file__).resolve().parent
DOCS = sorted(p for p in [*(ROOT/'.agents/skills').rglob('*.md'), *(ROOT/'docs/game').glob('*.md')]
              if '.bak' not in p.name)
LINK = re.compile(r'(?<!!)\[[^\]]*\]\(([^)\s]+)\)')
CODE_PATH = re.compile(r'`((?:phone/|\.agents/|docs/)[\w./-]+\.(?:py|js|sh|json|csv|md)|scripts/[\w./-]+\.(?:py|sh|tsv))`')


def slug(heading):
    text = re.sub(r'[`*_]', '', heading.strip().lower())
    text = re.sub(r'[^\w\- ]', '', text, flags=re.UNICODE)
    return text.replace(' ', '-')


def anchors(path):
    found = set()
    in_code = False
    for line in path.read_text(encoding='utf-8').splitlines():
        if line.startswith('```'):
            in_code = not in_code
        elif not in_code and re.match(r'#{1,6} ', line):
            found.add(slug(line.lstrip('#')))
    return found


class SkillDocs(unittest.TestCase):
    def test_docs_found(self):
        self.assertGreaterEqual(len(DOCS), 14)

    def test_relative_links_and_anchors_resolve(self):
        errors = []
        for doc in DOCS:
            for target in LINK.findall(doc.read_text(encoding='utf-8')):
                if re.match(r'[a-z]+:', target):
                    continue
                name, _, fragment = target.partition('#')
                dest = (doc.parent/name).resolve() if name else doc
                rel = doc.relative_to(ROOT)
                if not dest.exists():
                    errors.append(f'{rel}: missing {target}')
                elif fragment and dest.suffix == '.md' and fragment not in anchors(dest):
                    errors.append(f'{rel}: no heading {fragment} in {dest.name}')
        self.assertEqual(errors, [])

    def test_named_script_paths_exist(self):
        errors = []
        for doc in DOCS:
            for name in CODE_PATH.findall(doc.read_text(encoding='utf-8')):
                if not ((ROOT/name).exists() or (SCRIPTS.parent/name).exists() or (SCRIPTS/name.split('/')[-1]).exists()):
                    errors.append(f'{doc.relative_to(ROOT)}: `{name}` not found')
        self.assertEqual(errors, [])


if __name__ == '__main__':
    unittest.main()
