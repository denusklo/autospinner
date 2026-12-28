"""Offline checks of the agent-facing markdown: skills and docs/game. No device access.

Replaces prose that only restated or promised these facts: every relative link and
anchor resolves, and every script path named in backticks exists.
"""
import contextlib
import io
import json
import os
import re
import runpy
import shutil
import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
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
                shots = os.environ.get('TOS_SHOTS')   # builder worktree: local evidence is in the main folder
                if shots and name.startswith('phone/screenshots/') and (Path(shots)/name[len('phone/screenshots/'):]).exists():
                    continue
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
    'turn.py': ['--plan', '--wave', '--max-turns', 'Exit codes', '--team', '--use-team-ignores'], 'spin.sh': ['--first-combos', '--dry', '--team'],
    'team_profile.py': ['--schema', 'PRE-ENTRY CHECK', 'check', '--convert=start:N'],   # work order 87
    'drag.py': ['--capture-ref', '--plan-test', 'Exit codes'], 'freeze_live.py': ['--demo', '--fresh-limit', 'PvE'],
    'ask_user.py': ['--wait', '--card', 'RUNE STATES'], 'known_states.py': ['--crop', '--disguise-ruled-out'],
    'build_portrait_dataset.py': ['--pairs'], 'match_portrait.py': ['--cell'], 'layout.py': ['status', 'RE-TOUR', 'crop'], 'learn.py': ['answer', 'Which reader learns'],
    'inventory.py': ['capture', 'record', 'export'], 'teams.py': ['candidate'], 'glossary.py': ['--fetch'],
    'archive_sample.py': ['parent'], 'status.py': ['--capture', 'STATUS wave_changed='], 'scan_backpack.py': ['--max-slots', '--check', 'Exit codes', '--update', '--sort-check'],
    'update_scan.py': ['export', 'plan'], 'growth_read.py': ['--json', '--save-crop'], 'growth_plan.py': ['--goal', '--reserve', '--target-level'],
    'dismantle_candidates.py': ['--cache', '--out'], 'combo_video.py': ['--plan-log', '--box', 'COMBO_MAX'], 'rec_loop.py': ['--bit-rate', '--max-pieces', '--min-free-mb'],   # work order 94
    'combo.py': ['COMBO value=', 'seen(frames)'],
    'growth.py': ['--dry', '--wrap', '--where', 'Exit codes'],
    'replay_session.py': ['--tool', 'WORSE', 'RECORDING ENDS'],
    'solver_bench.py': ['--targets', 'WORK:', 'BOARDS:'],
    'defender_eval.py': ['table', 'loo', 'leave-one-out'],
    'fake_session.py': ['--battle', '--state', 'CANNOT SHOW ANOTHER OUTCOME', 'AGAINST A WAVE CONSTRAINT'],
    'helper.py': ['--card', 'HELPER_SELECTED', 'Exit codes', 'preset'],
    'touch_budget.py': ['--move-time-ms', '--profile', '--plan'],
    'stage_info.py': ['--dry', '--resume', 'READ-ONLY BY CONSTRUCTION', 'EXIT:'],   # work order 92
    'stage_entry.py': ['--confirm', '--no-sheet', '--select-team', 'THE STEPS', 'EXIT:'],   # work order 95
    'session_look.py': ['rows A.raw B.raw', 'same-shots', 'move RUN NAME', 'EXIT CODES'],   # work order 139
    'custom_stage.py': ['EMULATOR ONLY', 'set-skill', '--detail', 'NOT proven live'],   # issue #31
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
        elif word.startswith('phone/tools/') or word.startswith('.agents/skills/'):
            found.append(ROOT/word)
    return found


def help_in_process(path):
    """`path --help` run in this process: same argparse output and exit code, without a new interpreter
    (and its OpenCV/OCR imports) per script. Returns (exit code, stdout, stderr)."""
    out = io.TextIOWrapper(io.BytesIO(), encoding='utf-8')   # scripts call sys.stdout.reconfigure(...)
    err = io.TextIOWrapper(io.BytesIO(), encoding='utf-8')
    argv, sys.argv = sys.argv, [str(path), '--help']
    cwd, scripts_dir = os.getcwd(), str(path.parent)
    sys.path.insert(0, scripts_dir)
    code = 0
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                runpy.run_path(str(path), run_name='__main__')
            except SystemExit as exit_:
                code = exit_.code or 0
    finally:
        sys.argv = argv
        sys.path.remove(scripts_dir)
        os.chdir(cwd)
    out.flush(); err.flush()
    return code, out.buffer.getvalue().decode('utf-8'), err.buffer.getvalue().decode('utf-8')


def help_in_pipe(path, python):
    """A real child process with a plain Windows pipe (cp1252); returns the CompletedProcess (bytes)."""
    env = {k: v for k, v in os.environ.items() if k not in ('PYTHONIOENCODING', 'PYTHONUTF8')}
    return subprocess.run([str(python), '-B', str(path), '--help'], capture_output=True, env=env, timeout=60, cwd=ROOT)


class IndexCommands(unittest.TestCase):
    def test_every_index_command_exists_and_documents_itself(self):
        bash = shutil.which('bash')
        env = {k: v for k, v in os.environ.items() if k not in ('PYTHONIOENCODING', 'PYTHONUTF8')}
        env['TOS_SERIAL'] = 'offline-only'
        paths = [path for name in INDEX_ROOT for path in index_commands(name)]
        for path in paths:
            self.assertTrue(path.exists(), str(path))

        def one(path):
            if path.suffix == '.py':
                return path, *help_in_process(path)
            run = subprocess.run([bash, str(path), '--help'], capture_output=True, text=True, encoding='utf-8',
                                 timeout=60, env=env, cwd=ROOT)
            return path, run.returncode, run.stdout, run.stderr
        shells = [path for path in paths if path.suffix != '.py']
        with ThreadPoolExecutor(max_workers=8) as pool:   # the .sh helps only wait on bash start-up
            shell_results = {r[0]: r for r in pool.map(one, shells)}
        seen = 0
        for path in paths:
            _, code, stdout, stderr = shell_results[path] if path in shell_results else one(path)
            self.assertEqual(code, 0, f'{path.name}: {stderr[-300:]}')
            self.assertEqual(stderr.strip(), '', f'{path.name}: {stderr[-300:]}')
            for option in KEY_OPTIONS[path.name]:
                self.assertIn(option, stdout, f'{path.name} --help lacks {option}')
            seen += 1
        self.assertGreaterEqual(seen, 18)

    def test_help_survives_a_cp1252_pipe_and_shows_cjk(self):
        python = repo_python()
        paths = (SCRIPTS/'turn.py', SCRIPTS/'stage_plan.py', SCRIPTS/'drag.py', SCRIPTS/'screen.py')
        with ThreadPoolExecutor(max_workers=4) as pool:
            runs = list(pool.map(lambda path: help_in_pipe(path, python), paths))
        for path, run in zip(paths, runs):
            self.assertEqual(run.returncode, 0, path.name)
            self.assertTrue(any(ord(c) > 0x2e80 for c in run.stdout.decode('utf-8')), path.name)

    def test_each_skill_index_is_short_and_lists_commands(self):
        for name in INDEX_ROOT:
            lines = (SKILLS/name/'SKILL.md').read_text(encoding='utf-8').splitlines()
            self.assertLessEqual(len(lines), 40, name)
            self.assertTrue(index_commands(name), name)


class Wo83Facts(unittest.TestCase):
    """Regression for review 83 round 2: facts that two docs must state the same way."""

    @staticmethod
    def text(rel):
        return (ROOT/rel).read_text(encoding='utf-8')

    def test_selection_prompt_tap_count_depends_on_the_skill(self):
        for rel in ('.agents/skills/tos-phone-tour/LESSONS.md',):   # work order 91: the task text moved to GitHub issue 13; the facts stay in LESSONS
            text = self.text(rel)
            self.assertIn('ONE column tap', text, rel)
            self.assertIn('FIVE column taps', text, rel)
            self.assertNotIn('waits for ONE column tap', text, rel)
            self.assertNotIn('waits for one column tap', text, rel)
        self.assertIn('FIVE column taps', self.text('.agents/skills/tos-phone-tour/teams/preset-tohka.json'))   # work order 87: the facts moved into the team profiles

    def test_touch_rule_names_the_existing_convert_flag(self):
        self.assertIn('--convert', (ROOT/'phone/autospin.js').read_text(encoding='utf-8'))
        for rel in ('.agents/skills/tos-phone-tour/teams/preset-tohka.json',):   # work order 91: the open part is GitHub issue 5
            text = self.text(rel)
            self.assertIn('--convert', text, rel)
            self.assertIn('Not tried live', text.replace('not tried live', 'Not tried live'), rel)
        self.assertNotIn('Built so far: nothing', self.text('docs/game/preset-teams.md'))

    def test_cards_defines_its_report_key(self):
        text = self.text('docs/game/cards.md')
        self.assertIn('DYR =', text)
        self.assertNotIn('was not written when this page was made', text)

    def test_fee_is_not_a_flat_price_per_unit(self):
        for rel in ('docs/game/backlog.md', '.agents/skills/tos-backpack/SKILL.md', 'docs/game/cards.md'):
            text = self.text(rel)
            self.assertNotIn('fee of 100 per unit', text, rel)
            self.assertNotIn('100 for one unit', text, rel)
        self.assertIn('45,500', self.text('docs/game/cards.md'))

    def test_fee_rule_is_level_times_100_times_materials(self):
        """Review 83 round 3: one wording, with the source and both phone samples; no unmarked inference."""
        cards = self.text('docs/game/cards.md')
        self.assertIn('card Lv x 100 x number of materials', cards)
        self.assertIn('FEED-PLAN-REPORT', cards)
        self.assertIn('Lv 91 x 100 x 5 = 45,500', cards)
        self.assertIn('Lv 1 x 100 x 1 = 100', cards)
        self.assertIn('99 x 100 x 5 = 49,500', cards)
        for rel in ('docs/game/cards.md', 'docs/game/backlog.md', '.agents/skills/tos-backpack/SKILL.md', 'docs/game/README.md'):
            text = self.text(rel)
            self.assertNotIn('depends on the items', text, rel)
            self.assertNotIn('not on a flat price', text, rel)
            self.assertNotIn('fee 100,', text, rel)
        self.assertIn('Lv x 100 x number of materials', self.text('.agents/skills/tos-backpack/SKILL.md').replace('card Lv x 100', 'Lv x 100'))

    def test_selection_prompt_wording_in_the_actives_list(self):
        text = self.text('docs/game/preset-teams.md') + self.text('.agents/skills/tos-phone-tour/teams/preset-newbie.json')
        self.assertNotIn('a tap on a column opens a **selection prompt**', text)
        self.assertIn('ONE column tap (selection prompt)', text)


class Wo91Tasks(unittest.TestCase):
    """Work order 91: tasks are GitHub issues; backlog.md keeps rules and durable facts; no private data in the public repository."""

    @staticmethod
    def text(rel):
        return (ROOT/rel).read_text(encoding='utf-8')

    def test_backlog_says_where_tasks_live(self):
        text = self.text('docs/game/backlog.md')
        self.assertIn('## Tasks', text)
        self.assertIn('Fixes #N', text)
        for label in ('tool-gap', 'gate', 'reader', 'planner', 'operator-tools', 'needs-phone-proof', 'needs-user-decision', 'housekeeping', 'work-order'):
            self.assertIn('`' + label + '`', text, label)
        self.assertIn('PUBLIC', text)
        self.assertIn('picture on request', text)

    def test_backlog_keeps_the_user_quotes(self):
        text = self.text('docs/game/backlog.md')
        for quote in ('"never B"', '"till 90, +- 5 level"', '"only the new from [古神遺跡] where complete will got stone. not new one should not be complete again."'):
            self.assertIn(quote, text, quote)

    def test_backlog_has_no_private_data(self):
        text = self.text('docs/game/backlog.md')
        # by pattern only: this file must never hold an ID, not even as a literal to forbid
        self.assertIsNone(re.search(r'UID|@[a-z0-9-]+[.][a-z]', text))
        runs = [run for run in re.findall(r'[0-9]{8,}', text) if not re.fullmatch(r'20[0-9]{2}[01][0-9][0-3][0-9]', run)]   # dates (YYYYMMDD) are fine
        self.assertEqual(runs, [])

    def test_the_procedure_is_in_agents_and_the_policy(self):
        for rel in ('AGENTS.md', 'docs/shared-harness/REPOSITORY-POLICY.md'):
            text = self.text(rel)
            self.assertIn('Fixes #N', text, rel)
            self.assertIn('GitHub issues', text, rel)
            self.assertIn('backlog.md', text, rel)
        self.assertIn('merge ORDER --fixes N', self.text('AGENTS.md'))
        self.assertIn('--fixes N', self.text('docs/shared-harness/worktree.js'))


class Wo113Leftovers(unittest.TestCase):
    """Work order 113: the leftovers of issues #32, #53, #61, #29 and #37 that a docs test can hold."""

    @staticmethod
    def text(rel):
        return (ROOT/rel).read_text(encoding='utf-8')

    def test_the_tour_skill_says_never_press_back_before_the_reward_screens_are_read(self):   # issue #32
        card = self.text('.agents/skills/tos-phone-tour/SKILL.md').split('## Index')[0]
        self.assertIn('After a clear use the game buttons only', card)
        self.assertIn('read each reward screen', card)
        self.assertIn('never press BACK first', card)
        self.assertIn('離開戰鬥', card)
        self.assertLessEqual(len(self.text('.agents/skills/tos-phone-tour/SKILL.md').splitlines()), 40)   # the skill page keeps its size limit
        route = self.text('docs/game/touch-route.md')
        self.assertIn('**Never press BACK first**', route)
        # the rule stays in the plans that carry the recipe of the clear (a plan holds long text: only a yes or no is asserted)
        self.assertTrue('never BACK first' in self.text('.agents/skills/tos-phone-tour/plans/diva-hell.json'), 'diva-hell.json')
        self.assertTrue('BACK on result screens' in self.text('.agents/skills/tos-phone-tour/plans/gods-rift-nightmare.json'), 'gods-rift-nightmare.json')

    def test_the_damage_table_of_team_1_29_is_in_the_profile_and_the_page(self):   # issue #53
        page = self.text('docs/game/preset-teams.md')
        self.assertIn('engine.damage', page)
        self.assertIn('1.42', page)
        self.assertIn('about 65 plain moves', page)
        profile = json.loads(self.text('.agents/skills/tos-phone-tour/teams/1-29.json'))
        self.assertEqual(len(profile['engine']['damage']['moves']), 12)

    def test_the_direct_notice_and_the_retry_rules_name_things_that_the_tools_say(self):   # issue #61
        lessons = self.text('.agents/skills/tos-phone-tour/LESSONS.md')
        rule = lessons.split('Tell the commander yourself at every stop')[1].split('Refusals you may retry')[0]
        self.assertIn('commander.json', rule)                       # the pane is read from the file of the watchdog, never a fixed id
        self.assertIn('never a fixed pane id', rule)
        self.assertIn('herdr agent prompt', rule)
        for word in ('STOP', 'HAND', 'WAIT', 'QUESTION', 'RESULT'):
            self.assertIn(word, rule)
        self.assertIn('NOTICE FAILED', rule)
        retry = lessons.split('Refusals you may retry yourself')[1].split('Glowing or shocked runes')[0]
        for text in ('Capture age', 'Live attempt expired', 'Insufficient time for the touch stream', 'Insufficient time for the pacer self-test', 'Board comparison refused'):
            self.assertIn(text, retry)
            self.assertIn(text, self.text('.agents/skills/tos-phone-tour/scripts/drag.py'), f'the retry rule names a refusal that drag.py never prints: {text}')
        self.assertIn('up to 5 tries', retry)
        self.assertIn('ONE new gate reference', retry)
        for never in ('exit 3', 'down_attempted=True', 'Unknown or special rune', 'Phone is not awake', 'Game is not in the foreground'):
            self.assertIn(never, retry)
        self.assertIn('lesson 19', self.text('.agents/skills/tos-phone-tour/SKILL.md'))
        self.assertIn('commander pane read from the file of the watchdog', self.text('.agents/skills/tos-phone-tour/OPERATOR-HANDOVER.md'))

    def test_the_watchdog_defaults_in_the_readme_are_the_defaults_of_the_code(self):   # issue #61
        code = self.text('docs/shared-harness/watchdog/watchdog.py')
        self.assertIn("'--interval', type=float, default=10.0", code)
        self.assertIn("'--settle', type=float, default=10.0", code)
        readme = self.text('docs/shared-harness/watchdog/README.md')
        self.assertIn('Poll 10 s, settle 10 s', readme)
        self.assertIn('log_stats.py', readme)
        self.assertTrue((ROOT/'docs/shared-harness/watchdog/log_stats.py').is_file())

    def test_the_watchdog_readme_names_what_is_built_and_what_no_code_can_do(self):   # issue #29
        readme = self.text('docs/shared-harness/watchdog/README.md')
        for part in ('heartbeat.json', '--status', 'watchdog.sh', 'WATCHDOG NOT RUNNING', 'a check from outside'):
            self.assertIn(part, readme, part)
        self.assertIn('--status', self.text('docs/shared-harness/watchdog/watchdog.sh'))
        self.assertIn('heartbeat.json', self.text('docs/shared-harness/watch-job.js'))

    def test_the_manual_checks_page_closes_the_leftovers_of_issue_37(self):   # issue #37
        page = self.text('docs/shared-harness/MANUAL-CHECKS.md')
        self.assertIn('Last result', page)                          # the wait-for-file live check has a recorded result and a procedure
        self.assertIn('--no-extensions', page)
        self.assertIn('CLOSED without a run', page)                 # the eval sandbox: the owner's decision, no run
        self.assertIn('was not run in order 113', page)
        self.assertIn('83 findings', page)                          # the table of order 66
        self.assertIn('--status', page)


if __name__ == '__main__':
    unittest.main()
