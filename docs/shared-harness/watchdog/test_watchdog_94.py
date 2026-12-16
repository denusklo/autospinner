"""Status: COMPLETE
Tests of watchdog.py for work order 94 (issue #29) with a FAKE Herdr: the commander is found by its session, a commander that cannot be reached is told to the user (a file and a
herdr notification), a report that nobody answered is repeated once, a background job that ended is reported. No herdr, no pane, no clock: the sleeps are counted, not slept.
Run: python docs/shared-harness/watchdog/test_watchdog_94.py
"""
import json
from pathlib import Path
import tempfile
import unittest

import watchdog as w

HERE = Path(__file__).resolve().parent
SESSION = 'C:/sessions/commander-1.jsonl'


class Fake:
    """Pane list with sessions; every pane is a pi agent of workspace w1."""

    def __init__(self):
        self.panes_state = {}          # pane -> dict(status, text, session)
        self.prompts = []
        self.notes = []
        self.prompt_ok = True
        self.list_ok = True
        self.notify_ok = True

    def add(self, pane, text='', status='idle', session=None):
        self.panes_state[pane] = dict(status=status, text=text, session=session or f'C:/sessions/{pane}.jsonl')

    # the Herdr interface of the watchdog
    def panes(self, prefix):
        return [p for p in self.panes_state if p.startswith(prefix)]

    def agents(self):
        return {p: v['session'] for p, v in self.panes_state.items()} if self.list_ok else None

    def session_of(self, pane):
        return self.panes_state.get(pane, {}).get('session')

    def status(self, pane):
        return self.panes_state[pane]['status']

    def read(self, pane, lines):
        return '\n'.join(self.panes_state[pane]['text'].splitlines()[-lines:])

    def prompt(self, pane, text):
        self.prompts.append((pane, text))
        return self.prompt_ok

    def notify(self, title, body):
        self.notes.append((title, body))
        return self.notify_ok


class Base(unittest.TestCase):
    def setUp(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.tmp = Path(holder.name)
        self.fake = Fake()
        self.clock = [1_700_000_000.0]

    def dog(self, me='w1:pS', **kw):
        return w.Watchdog(me, self.fake, self.tmp, sleep=lambda s: None, clock=lambda: self.clock[0], **kw)

    def ident(self):
        return json.loads((self.tmp / 'commander.json').read_text(encoding='utf-8'))


class Commander(Base):
    def test_register_writes_the_pane_and_the_session(self):
        self.fake.add('w1:pS', session=SESSION)
        self.assertEqual(w.register(self.tmp, self.fake, 'w1:pS'), dict(pane='w1:pS', session=SESSION))
        self.assertEqual(self.ident(), dict(pane='w1:pS', session=SESSION))

    def test_the_commander_is_followed_to_a_new_pane_id(self):
        """2026-12-16: the commander pane was restarted under a new id and 75 prompts failed. The session is the same file: the new pane gets the prompt."""
        self.fake.add('w1:pS', session=SESSION)
        self.fake.add('w1:pB', 'A')
        w.register(self.tmp, self.fake, 'w1:pS')
        dog = self.dog()
        dog.poll()
        del self.fake.panes_state['w1:pS']
        self.fake.add('w1:pZ', session=SESSION)            # the same session, a new pane id
        self.fake.panes_state['w1:pB']['text'] = 'B'
        self.assertEqual(len(dog.poll()), 1)
        self.assertEqual([p for p, _ in self.fake.prompts], ['w1:pZ'])
        self.assertEqual(self.ident()['pane'], 'w1:pZ')
        self.assertIn('the commander pane is now w1:pZ', (self.tmp / 'log.txt').read_text(encoding='utf-8'))
        self.assertFalse((self.tmp / 'ALERT.txt').exists())

    def test_the_new_pane_of_the_commander_is_never_reported_as_a_worker(self):
        self.fake.add('w1:pS', session=SESSION)
        w.register(self.tmp, self.fake, 'w1:pS')
        dog = self.dog()
        dog.poll()
        del self.fake.panes_state['w1:pS']
        self.fake.add('w1:pZ', 'A', session=SESSION)
        dog.poll()
        self.fake.panes_state['w1:pZ']['text'] = 'B'
        self.assertEqual(dog.poll(), [])
        self.assertNotIn('w1:pZ', dog.state)

    def test_a_new_session_in_the_same_pane_is_adopted(self):
        self.fake.add('w1:pS', session=SESSION)
        w.register(self.tmp, self.fake, 'w1:pS')
        self.fake.add('w1:pB', 'A')
        dog = self.dog()
        dog.poll()
        self.fake.panes_state['w1:pS']['session'] = 'C:/sessions/commander-2.jsonl'   # a /new
        self.fake.panes_state['w1:pB']['text'] = 'B'
        self.assertEqual(len(dog.poll()), 1)
        self.assertEqual([p for p, _ in self.fake.prompts], ['w1:pS'])
        self.assertEqual(self.ident()['session'], 'C:/sessions/commander-2.jsonl')

    def test_register_in_a_new_pane_moves_a_running_watchdog(self):
        self.fake.add('w1:pS', session=SESSION)
        w.register(self.tmp, self.fake, 'w1:pS')
        self.fake.add('w1:pB', 'A')
        dog = self.dog()
        dog.poll()
        del self.fake.panes_state['w1:pS']                     # both the pane and the session are gone
        self.fake.add('w1:pN', session='C:/sessions/commander-9.jsonl')
        self.fake.panes_state['w1:pB']['text'] = 'B'
        self.assertEqual(len(dog.poll()), 1)                    # not reachable: kept pending
        self.assertEqual(self.fake.prompts, [])
        w.register(self.tmp, self.fake, 'w1:pN')               # `python watchdog.py --register` in the new commander pane
        self.assertEqual(len(dog.poll()), 1, 'the pending report arrives')
        self.assertEqual([p for p, _ in self.fake.prompts], ['w1:pN'])

    def test_without_an_identity_file_the_given_pane_is_used(self):
        self.fake.add('w1:pS', session=SESSION)
        self.fake.add('w1:pB', 'A')
        dog = self.dog()
        dog.poll()
        self.fake.panes_state['w1:pB']['text'] = 'B'
        dog.poll()
        self.assertEqual([p for p, _ in self.fake.prompts], ['w1:pS'])

    def test_a_failing_agent_list_keeps_the_last_pane(self):
        self.fake.add('w1:pS', session=SESSION)
        w.register(self.tmp, self.fake, 'w1:pS')
        self.fake.add('w1:pB', 'A')
        dog = self.dog()
        dog.poll()
        self.fake.list_ok = False
        self.fake.panes_state['w1:pB']['text'] = 'B'
        self.assertEqual(len(dog.poll()), 1)
        self.assertEqual([p for p, _ in self.fake.prompts], ['w1:pS'])


class Start(Base):
    """Review 94 High: a start from a pane always registers that pane; an old commander.json never wins."""

    def start(self, env_pane, *extra):
        import os
        old = os.environ.get('HERDR_PANE_ID')
        os.environ['HERDR_PANE_ID'] = env_pane
        try:
            return w.main(['--dir', str(self.tmp), '--settle', '0', '--once', *extra], herdr=self.fake)
        finally:
            if old is None:
                del os.environ['HERDR_PANE_ID']
            else:
                os.environ['HERDR_PANE_ID'] = old

    def test_an_old_commander_file_does_not_win_over_the_pane_that_starts_the_watchdog(self):
        self.fake.add('w1:pOLD', session='S_OLD')                 # the old commander pane is still open and idle (a handover)
        self.fake.add('w1:pNEW', session='S_NEW')
        self.fake.add('w1:pB', 'A')
        (self.tmp / 'commander.json').write_text(json.dumps(dict(pane='w1:pOLD', session='S_OLD')), encoding='utf-8')
        self.assertEqual(self.start('w1:pNEW'), 0)
        self.assertEqual(self.ident(), dict(pane='w1:pNEW', session='S_NEW'))
        self.fake.panes_state['w1:pB']['text'] = 'B'
        self.start('w1:pNEW')
        self.assertEqual([p for p, _ in self.fake.prompts], ['w1:pNEW'], 'the report goes to the pane that started the watchdog, never to the old one')

    def test_an_old_file_of_a_gone_pane_does_not_make_the_new_commander_unreachable(self):
        self.fake.add('w1:pNEW', session='S_NEW')
        self.fake.add('w1:pB', 'A')
        (self.tmp / 'commander.json').write_text(json.dumps(dict(pane='w1:pOLD', session='S_OLD')), encoding='utf-8')
        self.start('w1:pNEW')
        self.fake.panes_state['w1:pB']['text'] = 'B'
        self.start('w1:pNEW')
        self.assertEqual([p for p, _ in self.fake.prompts], ['w1:pNEW'])
        self.assertFalse((self.tmp / 'ALERT.txt').exists())

    def test_the_pane_argument_is_registered_too(self):
        self.fake.add('w1:pS', session='S_S')
        w.main(['w1:pS', '--dir', str(self.tmp), '--once'], herdr=self.fake)
        self.assertEqual(self.ident(), dict(pane='w1:pS', session='S_S'))


class Alert(Base):
    def lost_commander(self):
        self.fake.add('w1:pS', session=SESSION)
        w.register(self.tmp, self.fake, 'w1:pS')
        self.fake.add('w1:pB', 'A')
        dog = self.dog()
        dog.poll()
        del self.fake.panes_state['w1:pS']
        return dog

    def test_three_failed_polls_tell_the_user(self):
        dog = self.lost_commander()
        for n in (1, 2):
            dog.poll()
            self.assertFalse((self.tmp / 'ALERT.txt').exists(), f'{n} failed polls are no alert yet')
            self.assertEqual(self.fake.notes, [])
        dog.poll()
        alert = (self.tmp / 'ALERT.txt').read_text(encoding='utf-8')
        self.assertIn('the commander is not reachable for 3 polls in a row', alert)
        self.assertIn('--register', alert)
        self.assertEqual(len(self.fake.notes), 1)
        self.assertEqual(self.fake.notes[0][0], 'WATCHDOG: the commander is not reachable')
        dog.poll()
        self.assertEqual(len(self.fake.notes), 1, 'one notice, not one per poll')

    def test_again_after_thirty_more_failed_polls(self):
        dog = self.lost_commander()
        for _ in range(3 + 30):
            dog.poll()
        self.assertEqual(len(self.fake.notes), 2)

    def test_failed_prompts_count_too_and_the_report_stays_pending(self):
        self.fake.add('w1:pS', session=SESSION)
        w.register(self.tmp, self.fake, 'w1:pS')
        self.fake.add('w1:pB', 'A')
        dog = self.dog()
        dog.poll()
        self.fake.panes_state['w1:pB']['text'] = 'B'
        self.fake.prompt_ok = False
        for _ in range(3):
            self.assertEqual(len(dog.poll()), 1, 'the same report again')
        self.assertEqual(len(self.fake.prompts), 3)
        self.assertTrue((self.tmp / 'ALERT.txt').exists())
        self.assertIn('Pending report', (self.tmp / 'ALERT.txt').read_text(encoding='utf-8'))
        self.assertEqual(len(self.fake.notes), 1)
        self.fake.prompt_ok = True
        self.assertEqual(len(dog.poll()), 1)
        self.assertFalse((self.tmp / 'ALERT.txt').exists(), 'the alert goes when a prompt arrives')
        self.assertIn('the commander is reachable again', (self.tmp / 'log.txt').read_text(encoding='utf-8'))
        self.assertEqual(dog.poll(), [])

    def test_the_alert_file_is_the_notice_when_the_notification_fails(self):
        self.fake.notify_ok = False
        dog = self.lost_commander()
        for _ in range(3):
            dog.poll()
        self.assertTrue((self.tmp / 'ALERT.txt').exists())
        self.assertIn('no herdr notification', (self.tmp / 'debug.txt').read_text(encoding='utf-8'))

    def test_the_failure_count_survives_a_restart(self):
        dog = self.lost_commander()
        dog.poll()
        dog.poll()
        again = self.dog()
        again.poll()
        self.assertTrue((self.tmp / 'ALERT.txt').exists(), 'the third failed poll came from the second instance')

    def test_a_lookup_failure_that_ends_clears_the_alert_without_a_prompt(self):
        dog = self.lost_commander()
        for _ in range(3):
            dog.poll()
        self.fake.add('w1:pS2', session=SESSION)
        self.fake.panes_state['w1:pB']['text'] = 'A'
        dog.poll()
        self.assertFalse((self.tmp / 'ALERT.txt').exists())


class Repeat(Base):
    def reported(self):
        self.fake.add('w1:pS', session=SESSION)
        self.fake.add('w1:pB', 'A')
        dog = self.dog()
        dog.poll()
        self.fake.panes_state['w1:pB']['text'] = 'a plan is ready: send it?'
        self.assertEqual(len(dog.poll()), 1)
        return dog

    def test_repeated_once_after_ten_minutes_of_the_same_screen(self):
        dog = self.reported()
        self.clock[0] += 9 * 60
        self.assertEqual(dog.poll(), [], 'not yet at 9 minutes')
        self.clock[0] += 61
        msgs = dog.poll()
        self.assertEqual(len(msgs), 1)
        self.assertIn('pB has waited 10 min', msgs[0])
        self.assertIn('this is the one repeat', msgs[0])
        self.clock[0] += 3600
        self.assertEqual(dog.poll(), [], 'only once')
        self.assertEqual(len(self.fake.prompts), 2)

    def test_a_changed_screen_or_work_ends_the_waiting(self):
        dog = self.reported()
        self.clock[0] += 11 * 60
        self.fake.panes_state['w1:pB']['status'] = 'working'
        self.fake.panes_state['w1:pB']['text'] = 'Working\nthe commander answered'
        self.assertEqual(dog.poll(), [])
        self.assertNotIn('rep', dog.state['w1:pB'])
        self.fake.panes_state['w1:pB'].update(status='idle', text='done: all fine')
        self.clock[0] += 60
        first = dog.poll()
        self.assertEqual(len(first), 1)
        self.assertIn('stopped working', first[0])
        self.clock[0] += 11 * 60
        self.assertEqual(len(dog.poll()), 1, 'a new report waits its own ten minutes')

    def test_a_pane_that_was_never_reported_is_not_nagged(self):
        self.fake.add('w1:pS', session=SESSION)
        self.fake.add('w1:pB', 'A')
        dog = self.dog()
        dog.poll()
        self.clock[0] += 3 * 3600
        self.assertEqual(dog.poll(), [], 'the baseline of an idle pane is no report')

    def test_a_failed_prompt_does_not_use_up_the_repeat(self):
        dog = self.reported()
        self.clock[0] += 11 * 60
        self.fake.prompt_ok = False
        self.assertEqual(len(dog.poll()), 1)
        self.fake.prompt_ok = True
        self.assertEqual(len(dog.poll()), 1, 'the repeat comes again')
        self.assertEqual(dog.poll(), [])

    def test_the_repeat_can_be_switched_off(self):
        self.fake.add('w1:pS', session=SESSION)
        self.fake.add('w1:pB', 'A')
        dog = self.dog(repeat_min=0)
        dog.poll()
        self.fake.panes_state['w1:pB']['text'] = 'B'
        dog.poll()
        self.clock[0] += 5 * 3600
        self.assertEqual(dog.poll(), [])


class Jobs(Base):
    def job(self, name, **fields):
        folder = self.tmp / 'jobs'
        folder.mkdir(exist_ok=True)
        data = dict(name=name, command='node x.js', started=1_699_999_000, beat=int(self.clock[0]), status='running', exit=None, signal=None, last_line='', ended=None)
        data.update(fields)
        (folder / f'{name}.json').write_text(json.dumps(data), encoding='utf-8')

    def setUp(self):
        super().setUp()
        self.fake.add('w1:pS', session=SESSION)

    def test_an_ended_job_is_reported_once_with_exit_and_last_line(self):
        dog = self.dog()
        self.job('merge-92')
        self.assertEqual(dog.poll(), [], 'a running job with a fresh heartbeat is no news')
        self.job('merge-92', status='ended', exit=1, last_line='FAIL test_turn.py', ended=int(self.clock[0]))
        msgs = dog.poll()
        self.assertEqual(msgs, ['job merge-92 ended: exit 1, last line "FAIL test_turn.py";'])
        self.assertIn('job merge-92 ended: exit 1', self.fake.prompts[0][1])
        self.assertEqual(dog.poll(), [])
        self.assertEqual(self.dog().poll(), [], 'a restart does not report it again')

    def test_a_second_run_of_the_same_name_is_a_new_job(self):
        dog = self.dog()
        self.job('merge-92', status='ended', exit=0, last_line='ok', ended=1)
        self.assertEqual(len(dog.poll()), 1)
        self.job('merge-92', status='ended', exit=0, last_line='ok again', started=1_699_999_500, ended=2)
        self.assertEqual(len(dog.poll()), 1)

    def test_a_job_that_stopped_beating_is_reported_once(self):
        dog = self.dog()
        self.job('full', beat=int(self.clock[0]) - 10 * 60, last_line='running test_x.py')
        msgs = dog.poll()
        self.assertEqual(len(msgs), 1)
        self.assertIn('job full lost: no heartbeat for 10 min', msgs[0])
        self.assertEqual(dog.poll(), [])

    def test_a_job_that_was_lost_and_then_ended_is_reported_as_ended(self):
        """Review 94 Low: the PC slept, the job was reported lost, then it ended with exit 1: that must reach the commander."""
        dog = self.dog()
        self.job('merge-1', beat=int(self.clock[0]) - 10 * 60, last_line='running')
        self.assertIn('job merge-1 lost', dog.poll()[0])
        self.job('merge-1', status='ended', exit=1, last_line='FAIL x', ended=int(self.clock[0]))
        self.assertEqual(dog.poll(), ['job merge-1 ended: exit 1, last line "FAIL x";'])
        self.assertEqual(dog.poll(), [])

    def test_a_failed_prompt_keeps_the_job_report(self):
        dog = self.dog()
        self.job('merge-92', status='ended', exit=0, last_line='ok', ended=1)
        self.fake.prompt_ok = False
        self.assertEqual(len(dog.poll()), 1)
        self.fake.prompt_ok = True
        self.assertEqual(len(dog.poll()), 1)
        self.assertEqual(dog.poll(), [])

    def test_a_long_last_line_is_cut_and_a_signal_is_named(self):
        dog = self.dog()
        self.job('x', status='ended', exit=None, signal='SIGTERM', last_line='y' * 500, ended=1)
        text = dog.poll()[0]
        self.assertIn('signal SIGTERM', text)
        self.assertLess(len(text), 260)

    def test_a_broken_job_file_is_ignored(self):
        (self.tmp / 'jobs').mkdir()
        (self.tmp / 'jobs' / 'bad.json').write_text('{not json', encoding='utf-8')
        self.assertEqual(self.dog().poll(), [])


class Wrapper(unittest.TestCase):
    def test_the_new_commands_of_the_real_wrapper(self):
        calls = []
        agents = json.dumps({'result': {'agents': [
            {'agent': 'pi', 'pane_id': 'w1:pB', 'agent_session': {'value': 'S-B'}},
            {'agent': 'codex', 'pane_id': 'w1:pX', 'agent_session': {'value': 'S-X'}},
            {'agent': 'pi', 'pane_id': 'w1:pC'}]}})
        one = json.dumps({'result': {'agent': {'agent_status': 'idle', 'agent_session': {'value': 'S-B'}}}})

        def run(args):
            calls.append(tuple(args))
            return {('agent', 'list'): agents, ('agent', 'get', 'w1:pB'): one}.get(tuple(args), '')
        h = w.Herdr(run=run)
        self.assertEqual(h.agents(), {'w1:pB': 'S-B', 'w1:pC': None})
        self.assertEqual(h.session_of('w1:pB'), 'S-B')
        self.assertTrue(h.notify('T', 'body'))
        self.assertIn(('notification', 'show', 'T', '--body', 'body', '--sound', 'request', '--position', 'top-right'), calls)
        broken = w.Herdr(run=lambda args: None)
        self.assertIsNone(broken.agents())
        self.assertIsNone(broken.session_of('w1:pB'))
        self.assertFalse(broken.notify('T', 'b'))
        self.assertIsNone(w.Herdr(run=lambda args: 'not json').agents())


if __name__ == '__main__':
    unittest.main()
