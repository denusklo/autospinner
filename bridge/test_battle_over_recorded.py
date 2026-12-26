"""Work order 157 (issue #142): the session of 2026-12-26 played again, with the recorded frames, through the real service: HTTP, the real text reader, the real planner and gate. Needs that run folder of
the main folder (skipped without it: the frames show the account of the owner, so they are in no tracked file). No device, no adb. The same rules with made-up frames: test_battle_over.py.

What the service kept of that session: the planning frame and the live frame of each move, and only the LAST picture after it. The VICTORY picture of the first battle was saved by hand (a PNG of 540x1170
with the pixels of the recorder). Not recorded: the picture that the service refused (`bad_frame`); here it is a black one, which has the same text of refusal.
One test is about the session of the day before (issue #130): a heart in front of the enemy HP bar, and auto-wave stopped at the same enemy. With made-up frames: test_bridge.py, class Looks."""
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import seam  # noqa: E402, F401  (first: it sets the import path of the tools)
import board_answers  # noqa: E402
import clock as clocks  # noqa: E402
import cv2  # noqa: E402
import drag  # noqa: E402
import options  # noqa: E402
import phone_texts  # noqa: E402
import replay_client  # noqa: E402
import replay_session  # noqa: E402
import special_cells  # noqa: E402

replay_session.use_main_folder_data()
SHOTS = replay_session.data_root()
RUN = SHOTS / 'tailscale-test-20261225' / 'runs' / '20261226-123028-55e1'
BANNER = SHOTS / 'battle-20261226' / '022b-service-post.png'
FIRST, THIRD = 'drag-gate-1798259531166712700', 'drag-gate-1798260138683642600'   # the live picture before the move that won the first battle, and the one before the last move of the second
HAVE = BANNER.is_file() and all((RUN / name).is_file() for name in ('t001.ref.raw', 't003.ref.raw', f'{FIRST}.raw', f'{FIRST}.post.raw', f'{THIRD}.raw', f'{THIRD}.post.raw'))
HEART = [SHOTS / 'tailscale-test-20261225' / 'runs' / '20261225-232710-6605' / f'{name}.ref.raw' for name in ('t006', 't007', 't008')]   # three captures of one untouched screen; the second one has the heart
another = replay_client.another


@unittest.skipUnless(HAVE, 'the recorded session of 2026-12-26 is not on this machine')
class Session(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import known_states
        cls.before, known_states.REVIEW = known_states.REVIEW, Path(os.environ.get('TOS_REVIEW') or SHOTS.parent / 'datasets' / 'review')   # as test_bridge_replay.py
        cls.tmp = tempfile.TemporaryDirectory()
        cls.clock = clocks.Hand()
        cls.service = replay_client.Service(Path(cls.tmp.name), clock=cls.clock, speeds=dict(full=(('--search-ms=0', '--search-states=20000'), None)))

    @classmethod
    def tearDownClass(cls):
        import known_states
        cls.service.__exit__()
        cls.tmp.cleanup()
        known_states.REVIEW = cls.before

    def setUp(self):
        self.app = self.service.app()
        self.addCleanup(self.app.http.close)

    def raw(self, name):
        return (RUN / name).read_bytes()

    def played(self, flags, planning, gate):
        """The recorded move: the rules of the owner, the plan on the recorded picture, and the GO for the recorded live picture."""
        self.app.start()
        self.app.rules(flags)
        plan = self.app.plan(self.raw(planning))
        self.assertIn('plan', plan, plan)
        self.assertTrue(self.app.confirm(plan['plan'], lambda: self.raw(f'{gate}.raw'))['go'])
        return plan['plan']

    def after(self, plan, picture, wait):
        self.clock.forward(wait)
        answer = self.app.result(plan, picture)
        text = self.service.bridge.session.text
        until = time.monotonic() + 100
        while text is not None and not text.done() and time.monotonic() < until:   # the clock of the service stands still; the real reader needs its seconds
            time.sleep(0.05)
        return answer

    def ended(self, answer, line, to_check=True):
        self.assertEqual((answer['battle_over'], answer['wave'], answer['settled'], answer['rules_now']), (True, 'unknown', False, dict(line=line, open=to_check)), answer)
        self.assertNotEqual(line, options.PLAIN)
        refused = self.app.plan(self.raw(f'{FIRST}.post.raw'))['refused']   # the board of the next battle, as the owner had it in front of him
        self.assertEqual((refused['code'], refused['phone']), ('battle_over', phone_texts.LATER['battle_over']), refused)
        stepped = self.app.post('session/wave', dict(step='next'))
        self.assertEqual((stepped['wave'], stepped['flags'], stepped['rules_now']), (2, {}, dict(line='plain', open=False)), stepped)
        plan = self.app.plan(another(self.raw(f'{FIRST}.post.raw')))
        self.assertEqual((plan['wave'], plan['rules_now'], [r['rule'] for r in plan['rules'] if r['source'] == 'the user, this wave']), (2, dict(line='plain', open=False), []), plan)

    def test_the_first_battle_victory_and_then_a_black_screen(self):
        """12:32: before, the answer to the black picture was `bad_frame`, and `battle_over` came three minutes later with the first picture of the next stage, beside `wave: changed`."""
        counts, reason = special_cells.blessed_answered(board_answers.review_dir())   # the call of turn.shield_marks: this board has a shielded rune
        if not counts:   # the second machine of the tests refuses the saved answers whose evidence has the paths of this PC (work order 134, class D)
            self.skipTest(f'the saved answer of the owner for a shielded rune does not count on this machine: {reason}')
        flags = {'--keep': 'g,first', '--shield-rule': 'keep_one'}   # (work order 170: he had marked Wood in `Never in 1st batch`; the row is `Never clear` with `1st only` now)
        plan = self.played(flags, 't001.ref.raw', FIRST)
        banner = cv2.cvtColor(cv2.imread(str(BANNER)), cv2.COLOR_BGR2RGB).tobytes()
        answer = self.after(plan, banner, 5)   # the last picture with a board. Nobody has read it yet
        self.assertEqual((answer['settled'], answer['again']['phone']), (False, 'The board still moves.'), answer)
        black = bytes(drag.RAW_BYTES)
        answer = self.after(plan, black, 1.6)
        self.assertEqual(answer['again']['phone'], phone_texts.NO_BOARD, answer)
        self.ended(self.after(plan, black, 2), options.line(flags))   # (the words of the line belong to options.py: since work order 169 a rune type is a sign there)

    def test_the_second_battle_a_reward_screen_without_a_word(self):
        """12:42: the banner was on a picture that nobody read, and the last one was a reward screen. Before: `wave: unknown`, `battle_over: false`, 32 s after the move."""
        flags = {'--total-combos': 'max'}
        plan = self.played(flags, 't003.ref.raw', THIRD)
        reward = self.raw(f'{THIRD}.post.raw')
        answer = self.after(plan, reward, 20)
        self.assertEqual(answer['again']['phone'], phone_texts.NO_BOARD, answer)
        answer = self.after(plan, another(reward), 12.8)
        self.assertEqual(answer['screen'], 'other', answer)
        self.ended(answer, options.line(flags), to_check=False)   # work order 158: as many combos as possible is right for each enemy, so it is never to check. It ends with the battle all the same

    @unittest.skipUnless(all(path.is_file() for path in HEART), 'the recorded session of 2026-12-25 is not on this machine')
    def test_auto_goes_on_behind_a_heart(self):
        """23:31:41 to 23:31:43: the planning picture had the HP bar at the columns 235 to 313 (a heart stood in front of its left end), the live picture at 228 to 313. Before: `wave_not_same`, and auto stopped at the
        same enemy. That live picture was not kept: the next planning picture of the same screen stands for it."""
        whole, heart, live = (path.read_bytes() for path in HEART)
        self.app.start(mode='auto-wave')
        self.app.post('session/wave', dict(step='same', icon_read='unknown'))
        need = self.app.plan(heart)
        self.assertEqual((need['need']['code'], need['auto']['may_continue']), ('bar_hidden', True), need)
        plan = self.app.plan(another(heart), whole, another(whole))
        self.assertIn('plan', plan, plan)
        self.assertTrue(self.app.confirm(plan['plan'], lambda: live)['go'])


if __name__ == '__main__':
    unittest.main()
