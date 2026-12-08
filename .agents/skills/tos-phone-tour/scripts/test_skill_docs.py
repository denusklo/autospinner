"""Offline checks of the agent-facing markdown: skills and docs/game. No device access.

Replaces prose that only restated or promised these facts: every relative link and
anchor resolves, and every script path named in backticks exists.
"""
import json
import os
import re
import shutil
import subprocess
import sys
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
        self.assertGreaterEqual(len(DOCS), 7)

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


SKILLS = ROOT/'.agents/skills'


class SafetyCardAndLayouts(unittest.TestCase):
    def test_safety_card_is_short_and_complete(self):
        text = (SKILLS/'tos-phone-tour/SKILL.md').read_text(encoding='utf-8')
        card = re.search(r'## Safety card\n(.*?)\n## ', text, re.S).group(1).strip().splitlines()
        self.assertLessEqual(len(card), 15)
        body = '\n'.join(card)
        for word in ('Approvals', 'Never withdraw', 'Never resend', 'Stop and ask', 'PvE only', 'Game hang', 'One agent'):
            self.assertIn(word, body)

    def test_domain_skills_stay_short(self):
        for name in ('tos-backpack', 'tos-team-glossary'):
            lines = (SKILLS/name/'SKILL.md').read_text(encoding='utf-8').splitlines()
            self.assertLessEqual(len(lines), 60, name)

    def test_warning_scan_knows_withdraw_and_purchase(self):
        source = (SCRIPTS/'screen.py').read_text(encoding='utf-8')
        for word in ('撤退', '放棄', '購買', '魔法石', '稀有', '潛力'):
            self.assertIn(word, source)

    def test_current_layout_data(self):
        base = SCRIPTS.parent/'layouts'
        version = (base/'CURRENT').read_text(encoding='utf-8').strip()
        data = json.loads((base/version/'places.json').read_text(encoding='utf-8'))
        self.assertEqual(data['version'], version)
        self.assertGreater(len(data['places']), 10)
        for place in data['places']:
            self.assertEqual(set(place), {'name', 'tap', 'opens', 'exit', 'risk', 'seen_in', 'status', 'from'}, place['name'])
            x, y = place['tap']
            self.assertTrue(0 <= x < 1080 and 0 <= y < 2340, place['name'])


# Index commands of each SKILL.md: the --help of every command must exit 0 and mention its key options.
KEY_OPTIONS = {
    'snap.sh': ['RUN_DIR'], 'step.sh': ['--scan-warnings'], 'prep.sh': ['RUN_DIR'], 'enter.sh': ['spends stamina'],
    'screen.py': ['--json', '--live'], 'ocr.py': ['--expect', '--region'],
    'stage_plan.py': ['--schema', 'WAVE FIELDS'], 'wave_id.py': ['record', 'identify'],
    'turn.py': ['--plan', '--wave', '--max-turns', 'Exit codes'], 'spin.sh': ['--first-combos', '--dry'],
    'drag.py': ['--capture-ref', '--plan-test', 'Exit codes'], 'freeze_live.py': ['--demo', '--fresh-limit', 'PvE'],
    'ask_user.py': ['--wait', '--card', 'RUNE STATES'], 'known_states.py': ['--crop', '--disguise-ruled-out'],
    'build_portrait_dataset.py': ['--pairs'], 'match_portrait.py': ['--cell'],
    'inventory.py': ['capture', 'record', 'export'], 'teams.py': ['candidate'], 'glossary.py': ['--fetch'],
    'archive_sample.py': ['parent'],
}
INDEX_ROOT = {'tos-phone-tour': SCRIPTS, 'tos-backpack': SCRIPTS, 'tos-team-glossary': ROOT/'.agents/skills/tos-team-glossary/scripts'}


def repo_python():
    """The repository venv when it is intact, else the interpreter running this test."""
    venv = ROOT/'.venv'
    exe = venv/'Scripts/python.exe'
    return exe if exe.exists() and (venv/'pyvenv.cfg').exists() else Path(sys.executable)


def index_commands(name):
    text = (SKILLS/name/'SKILL.md').read_text(encoding='utf-8')
    table = text[text.index('## Index'):]
    found = []
    for token in re.findall(r'`([^`]+)`', table):
        word = token.split()[0]
        if word.startswith('$S/'):
            found.append(INDEX_ROOT[name]/word[3:])
        elif word.startswith('phone/tools/'):
            found.append(ROOT/word)
    return found


class IndexCommands(unittest.TestCase):
    def test_every_index_command_exists_and_documents_itself(self):
        python = repo_python()
        bash = shutil.which('bash')
        # A plain Windows pipe (cp1252): the help holds CJK text and must still print.
        env = {k: v for k, v in os.environ.items() if k not in ('PYTHONIOENCODING', 'PYTHONUTF8')}
        env['TOS_SERIAL'] = 'offline-only'
        seen = 0
        for name in INDEX_ROOT:
            for path in index_commands(name):
                self.assertTrue(path.exists(), str(path))
                cmd = [str(python), '-B', str(path), '--help'] if path.suffix == '.py'                     else [bash, str(path), '--help']
                run = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', timeout=60, env=env, cwd=ROOT)
                self.assertEqual(run.returncode, 0, f'{path.name}: {run.stderr[-300:]}')
                self.assertEqual(run.stderr.strip(), '', f'{path.name}: {run.stderr[-300:]}')
                for option in KEY_OPTIONS[path.name]:
                    self.assertIn(option, run.stdout, f'{path.name} --help lacks {option}')
                seen += 1
        self.assertGreaterEqual(seen, 18)

    def test_help_survives_a_cp1252_pipe_and_shows_cjk(self):
        env = {k: v for k, v in os.environ.items() if k not in ('PYTHONIOENCODING', 'PYTHONUTF8')}
        python = repo_python()
        for path in (SCRIPTS/'turn.py', SCRIPTS/'stage_plan.py', SCRIPTS/'drag.py', SCRIPTS/'screen.py'):
            run = subprocess.run([str(python), '-B', str(path), '--help'],
                                 capture_output=True, env=env, timeout=60, cwd=ROOT)
            self.assertEqual(run.returncode, 0, path.name)
            self.assertTrue(any(ord(c) > 0x2e80 for c in run.stdout.decode('utf-8')), path.name)

    def test_each_skill_index_is_short_and_lists_commands(self):
        for name in INDEX_ROOT:
            lines = (SKILLS/name/'SKILL.md').read_text(encoding='utf-8').splitlines()
            self.assertLessEqual(len(lines), 40, name)
            self.assertTrue(index_commands(name), name)


if __name__ == '__main__':
    unittest.main()
