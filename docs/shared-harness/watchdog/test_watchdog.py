"""Status: COMPLETE
Tests of watchdog.py (work order 86, E) with a FAKE Herdr: scripted pane lists, agent status and screen text. No herdr, no pane, no clock: the sleeps are counted, not slept.
Run: python docs/shared-harness/watchdog/test_watchdog.py
"""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

import watchdog as w

HERE = Path(__file__).resolve().parent
ME = 'w1:pS'


class FakeHerdr:
    """panes: {pane: dict(status, text)}; `script` is a list of callables run before each read of the pane, to change the screen between two reads."""

    def __init__(self):
        self.panes = {}
        self.prompts = []
        self.reads = []

    def add(self, pane, text='', status='idle', agent='pi'):
        self.panes[pane] = dict(status=status, text=text, agent=agent)

    def panes_list(self, prefix):
        return [p for p, v in self.panes.items() if p.startswith(prefix) and v['agent'] == 'pi']

    # the Herdr interface of the watchdog
    def status(self, pane):
        return self.panes[pane]['status']

    def read(self, pane, lines):
        self.reads.append((pane, lines))
        text = self.panes[pane]['text']
        return '\n'.join(text.splitlines()[-lines:])

    def prompt(self, pane, text):
        self.prompts.append((pane, text))

    def panes(self, prefix):   # noqa: F811 (the method name of Herdr; the dict above is `self.panes`, so the list is built here)
        raise AssertionError('replaced in make()')


def make(tmp, fake, **kw):
    fake_api = type('Api', (), {})()
    fake_api.panes = fake.panes_list
    fake_api.status, fake_api.read, fake_api.prompt = fake.status, fake.read, fake.prompt
    sleeps = []
    clock = [1_700_000_000.0]
    dog = w.Watchdog(ME, fake_api, tmp, sleep=sleeps.append, clock=lambda: clock[0], **kw)
    dog.sleeps = sleeps
    return dog


class Base(unittest.TestCase):
    def setUp(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.tmp = Path(holder.name)
        self.fake = FakeHerdr()


class BlindSpot(Base):
    def test_a_pane_that_worked_less_than_one_poll_and_stopped_with_a_question_is_reported(self):
        """The 35 minutes of 2026-12-14: no working state was ever seen between two polls, but the idle screen changed."""
        self.fake.add('w1:pB', 'done with the last task\n> ')
        dog = make(self.tmp, self.fake)
        self.assertEqual(dog.poll(), [], 'first sight: the baseline, no report')
        self.fake.panes['w1:pB']['text'] = 'done with the last task\n> \nI have a question: which board is right?\n> '
        msgs = dog.poll()
        self.assertEqual(len(msgs), 1, msgs)
        self.assertIn('pB is idle and its screen changed since the last report', msgs[0])
        self.assertEqual(len(self.fake.prompts), 1)
        self.assertEqual(self.fake.prompts[0][0], ME)
        self.assertTrue(self.fake.prompts[0][1].startswith('WATCHDOG: pB is idle'))
        self.assertEqual(dog.sleeps, [10.0], 'the change was re-read after the settle time before it was believed')

    def test_once_per_change(self):
        self.fake.add('w1:pB', 'A')
        dog = make(self.tmp, self.fake)
        dog.poll()
        self.fake.panes['w1:pB']['text'] = 'B'
        self.assertEqual(len(dog.poll()), 1)
        for _ in range(3):
            self.assertEqual(dog.poll(), [], 'the same text is not reported again')
        self.fake.panes['w1:pB']['text'] = 'C'
        self.assertEqual(len(dog.poll()), 1, 'a new change is reported')
        self.assertEqual(len(self.fake.prompts), 2)

    def test_a_text_that_is_still_changing_waits_for_the_next_poll(self):
        self.fake.add('w1:pB', 'A')
        dog = make(self.tmp, self.fake)
        dog.poll()
        shown = []
        real = self.fake.read

        def flicker(pane, lines):
            if pane == 'w1:pB' and lines == dog.lines:         # the reads of the text hash (the busy test reads 8 lines)
                shown.append(1)
                self.fake.panes[pane]['text'] = 'B' if len(shown) == 1 else 'B-more'   # the first hash read sees B, every later one B-more
            return real(pane, lines)
        dog.herdr.read = flicker
        self.assertEqual(dog.poll(), [], 'the text moved while it was re-read: not stable, no report yet')
        self.assertEqual(len(dog.poll()), 1, 'stable at the next poll: reported')

    def test_a_pane_that_goes_on_working_after_the_settle_time_is_not_reported_as_idle(self):
        self.fake.add('w1:pB', 'A')
        dog = make(self.tmp, self.fake)
        dog.poll()
        self.fake.panes['w1:pB']['text'] = 'B'
        calls = []

        def status(pane):
            calls.append(pane)
            return 'idle' if len(calls) < 2 else 'working'   # idle at the first look, working again after the settle time
        dog.herdr.status = status
        self.assertEqual(dog.poll(), [])
        self.assertEqual(dog.state['w1:pB']['now'], 'working')

    def test_the_change_of_a_line_above_the_hashed_lines_is_no_change(self):
        top = '\n'.join(f'line {i}' for i in range(40))
        self.fake.add('w1:pB', top)
        dog = make(self.tmp, self.fake, lines=10)
        dog.poll()
        self.fake.panes['w1:pB']['text'] = top.replace('line 3\n', 'LINE 3\n')
        self.assertEqual(dog.poll(), [])
        self.fake.panes['w1:pB']['text'] = top + '\nnew last line'
        self.assertEqual(len(dog.poll()), 1)

    def test_colours_and_trailing_blanks_do_not_count(self):
        self.fake.add('w1:pB', 'hello \x1b[31mworld\x1b[0m   \n> ')
        dog = make(self.tmp, self.fake)
        dog.poll()
        self.fake.panes['w1:pB']['text'] = 'hello world\n>\n\n\n'
        self.assertEqual(dog.poll(), [])
        self.assertEqual(w.tail_hash('a\x1b[1mb\x1b[0m  \n\n', 5), w.tail_hash('ab', 5))

    def test_the_state_survives_a_restart(self):
        self.fake.add('w1:pB', 'A')
        make(self.tmp, self.fake).poll()
        self.fake.panes['w1:pB']['text'] = 'B'
        again = make(self.tmp, self.fake)
        self.assertEqual(len(again.poll()), 1)
        self.assertEqual(make(self.tmp, self.fake).poll(), [], 'a third instance knows that B was reported')


class Failures(Base):
    def test_a_failed_read_is_no_change_and_no_report(self):
        """Review 86 round 2 (Low): one failed `herdr pane read` gave two false reports (blank screen, then the text again)."""
        self.fake.add('w1:pB', 'A question waits here')
        dog = make(self.tmp, self.fake)
        dog.poll()
        shown = self.fake.panes['w1:pB']['text']
        self.fake.panes['w1:pB']['text'] = ''
        self.assertEqual(dog.poll(), [], 'an unreadable pane is not judged')
        self.fake.panes['w1:pB']['text'] = shown
        self.assertEqual(dog.poll(), [], 'the same text again is no change')
        self.assertEqual(self.fake.prompts, [])

    def test_a_failed_prompt_keeps_the_report_for_the_next_poll(self):
        self.fake.add('w1:pB', 'A')
        dog = make(self.tmp, self.fake)
        dog.poll()
        self.fake.panes['w1:pB']['text'] = 'B'
        sent = []
        dog.herdr.prompt = lambda pane, text: sent.append(text) or len(sent) > 1   # the first prompt fails (False), the second is taken
        self.assertEqual(len(dog.poll()), 1)
        self.assertEqual(len(dog.poll()), 1, 'reported again: the first prompt did not arrive')
        self.assertEqual(dog.poll(), [], 'and not a third time')
        self.assertEqual(len(sent), 2)

    def test_the_real_wrapper_tells_a_failed_command_from_an_empty_answer(self):
        h = w.Herdr(run=lambda args: None)
        self.assertFalse(h.prompt('w1:pS', 'x'))
        self.assertEqual(h.read('w1:pB', 8), '')
        self.assertEqual((h.panes('w1:'), h.status('w1:pB')), ([], ''))
        self.assertTrue(w.Herdr(run=lambda args: '').prompt('w1:pS', 'x'))


class OldRules(Base):
    def test_working_to_idle_is_reported_once_and_the_same_screen_is_not_reported_twice(self):
        self.fake.add('w1:pB', 'busy', status='working')
        dog = make(self.tmp, self.fake)
        self.assertEqual(dog.poll(), [])
        self.fake.panes['w1:pB'].update(status='idle', text='all done')
        msgs = dog.poll()
        self.assertEqual(len(msgs), 1)
        self.assertRegex(msgs[0], r'^pB stopped working at \d\d:\d\d;$')
        self.assertEqual(dog.sleeps, [10.0])
        self.assertEqual(dog.poll(), [], 'the text rule does not report the screen that the edge rule reported')

    def test_a_pause_between_two_tool_calls_is_not_a_stop(self):
        self.fake.add('w1:pB', 'busy', status='working')
        dog = make(self.tmp, self.fake)
        dog.poll()
        self.fake.panes['w1:pB'].update(status='idle')
        calls = []
        base = dog.herdr.status

        def status(pane):
            calls.append(1)
            return 'idle' if len(calls) < 2 else 'working'
        dog.herdr.status = status
        self.assertEqual(dog.poll(), [])
        self.assertEqual(dog.state['w1:pB']['now'], 'working')

    def test_the_word_working_in_the_last_lines_counts_as_working(self):
        self.fake.add('w1:pB', 'x\nWorking... (esc to interrupt)', status='idle')
        dog = make(self.tmp, self.fake)
        dog.poll()
        self.assertEqual(dog.state['w1:pB']['now'], 'working')

    def test_inside_one_command_for_20_minutes_once_per_step(self):
        self.fake.add('w1:pB', 'Working\nElapsed 5m', status='working')
        dog = make(self.tmp, self.fake)
        for minutes, expect in ((5, 0), (19, 0), (20, 1), (25, 0), (39, 0), (40, 1), (41, 0)):
            self.fake.panes['w1:pB']['text'] = f'Working\nElapsed {minutes}m'
            msgs = dog.poll()
            self.assertEqual(len(msgs), expect, (minutes, msgs))
            if expect:
                self.assertIn(f'inside one command for {minutes} min', msgs[0])
        self.fake.panes['w1:pB'].update(status='idle', text='done')
        dog.poll()
        self.assertNotIn('long', dog.state['w1:pB'], 'the step counter is cleared when the pane stops')

    def test_the_commander_is_never_reported_nor_a_pane_of_another_agent_or_workspace(self):
        self.fake.add(ME, 'A')
        self.fake.add('w1:pD', 'A', agent='codex')
        self.fake.add('w2:pE', 'A')
        dog = make(self.tmp, self.fake)
        dog.poll()
        for pane in (ME, 'w1:pD', 'w2:pE'):
            self.fake.panes[pane]['text'] = 'B'
        self.fake.panes[ME].update(status='working')
        self.assertEqual(dog.poll(), [])
        self.fake.panes[ME].update(status='idle')
        self.assertEqual(dog.poll(), [])
        self.assertEqual(self.fake.prompts, [])
        self.assertNotIn(ME, dog.state)
        self.assertFalse([r for r in self.fake.reads if r[0] == ME], 'the commander pane is not even read')

    def test_several_panes_give_one_prompt_with_all_messages(self):
        for pane in ('w1:pB', 'w1:pC'):
            self.fake.add(pane, 'A')
        dog = make(self.tmp, self.fake)
        dog.poll()
        for pane in ('w1:pB', 'w1:pC'):
            self.fake.panes[pane]['text'] = 'B'
        msgs = dog.poll()
        self.assertEqual(len(msgs), 2)
        self.assertEqual(len(self.fake.prompts), 1)
        self.assertIn('pB is idle', self.fake.prompts[0][1])
        self.assertIn('pC is idle', self.fake.prompts[0][1])
        self.assertIn('pB is idle', (self.tmp / 'log.txt').read_text(encoding='utf-8'))


class HerdrWrapper(unittest.TestCase):
    def test_the_commands_and_the_parsing_of_the_real_wrapper(self):
        calls = []
        answers = {
            ('pane', 'list'): json.dumps({'result': {'panes': [{'pane_id': 'w1:pB', 'agent': 'pi'}, {'pane_id': 'w1:pX', 'agent': 'codex'}, {'pane_id': 'w2:pQ', 'agent': 'pi'}]}}),
            ('agent', 'get', 'w1:pB'): json.dumps({'result': {'agent': {'agent_status': 'working'}}}),
            ('pane', 'read', 'w1:pB', '--source', 'visible', '--lines', '8'): 'Working',
        }

        def run(args):
            calls.append(tuple(args))
            return answers.get(tuple(args), '')
        h = w.Herdr(binary='herdr', run=run)
        self.assertEqual(h.panes('w1:'), ['w1:pB'])
        self.assertEqual(h.status('w1:pB'), 'working')
        self.assertEqual(h.read('w1:pB', 8), 'Working')
        h.prompt('w1:pS', 'hello')
        self.assertIn(('agent', 'prompt', 'w1:pS', 'hello'), calls)
        broken = w.Herdr(run=lambda args: 'not json')
        self.assertEqual((broken.panes('w1:'), broken.status('w1:pB')), ([], ''))


def git_bash():
    """Git's bash (the commander runs the script in Git Bash). The first `bash` on a Windows PATH can be the WSL one, which cannot read a Windows path."""
    git = shutil.which('git')
    if not git:
        return None
    for root in Path(git).resolve().parents:          # ...\Git\cmd\git.exe or ...\Git\mingw64\bin\git.exe
        for rel in ('bin/bash.exe', 'usr/bin/bash.exe'):
            if (root / rel).is_file():
                return str(root / rel)
    return shutil.which('bash') if __import__('os').name != 'nt' else None


@unittest.skipUnless(git_bash(), 'Git bash not found')
class StartScript(unittest.TestCase):
    def test_syntax_and_the_call_of_the_python_file(self):
        self.assertEqual(subprocess.run([git_bash(), '-n', str(HERE / 'watchdog.sh')]).returncode, 0)
        text = (HERE / 'watchdog.sh').read_text(encoding='utf-8')
        self.assertIn('watchdog.py', text)
        self.assertIn('rm -f "$D/STOP"', text)
        self.assertNotIn('\r', text, 'a bash script must have LF line ends')

    def test_runs_once_with_a_fake_herdr_on_the_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            fake = tmp / 'herdr'
            fake.write_text('#!/usr/bin/env bash\ncase "$1 $2" in\n"pane list") echo \'{"result":{"panes":[]}}\';;\nesac\nexit 0\n', encoding='utf-8', newline='\n')
            fake.chmod(0o755)
            env = {**__import__('os').environ, 'WATCHDOG_DIR': str(tmp / 'wd'), 'HERDR_BIN': str(fake), 'WATCHDOG_PYTHON': __import__('sys').executable}
            done = subprocess.run([git_bash(), str(HERE / 'watchdog.sh'), ME, '--once'], env=env, capture_output=True, text=True, timeout=60)
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertTrue((tmp / 'wd' / 'state.json').is_file())


if __name__ == '__main__':
    unittest.main()
