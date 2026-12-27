"""Work order 176: a screen on which nothing moves. Two captures of it are equal pixel for pixel, and only the time stamp of the phone tells them from ONE capture that came two times. The first is a new picture in each
call, the second is `old_frame` (more of that: test_bridge.py, class OldFrames, and test_bridge_frames.py, class Stamps).

Class Still: the pictures of test_bridge.py, over HTTP. Class Owner: the six calls that were refused in a battle of the owner (2026-12-27, 21:28:58 to 21:29:32), with his recorded pictures, the time stamps of his phone
and the real text reader. It is skipped without that run folder of the main folder: the pictures show his account, so they are in no tracked file. No device, no adb."""
import os
from pathlib import Path
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_bridge as base  # noqa: E402  (first: it sets the import path of the tools)
import clock as clocks  # noqa: E402
import cv2  # noqa: E402
import drag  # noqa: E402
import replay_client  # noqa: E402
import replay_session  # noqa: E402

raw, filled, frame, other_board, taken = base.raw, base.filled, base.frame, base.other_board, replay_client.taken


class Still(base.Http):
    """`self.app` gives a picture without a time stamp a new one at each send: the same bytes two times are two captures of one still screen. `self.capture` makes ONE capture: it keeps its stamp."""

    def setUp(self):
        super().setUp()
        self.still = raw(filled(60), other_board())   # the screen after a move of `move`

    def code(self, answer):
        return (answer.get('refused') or {}).get('code')

    def move(self, mode='preview', screen=None):
        """A session in MODE with a move that was sent from SCREEN: the live picture is equal to the planning picture."""
        screen = screen or raw(filled(80))
        if mode == 'auto-wave':
            self.auto(screen)
        else:
            self.app.start(enemy_read=False)   # (as the owner plays: nothing asks about the icon)
        return self.go(screen, screen)

    def test_the_next_turn_in_each_mode(self):
        """Each picture after the move is the same, from the watch of the move to the GO for the next one: Plan, Plan again, Go; Auto; the switch "no Go"."""
        for mode, word in (('preview', {}), ('auto-wave', {}), ('preview', dict(nobody_looks=True))):
            with self.subTest(mode, **word):
                plan = self.move(mode)
                self.assertIs(self.app.result(plan, self.still)['settled'], False)
                self.clock.forward(1.5)
                answer = self.app.result(plan, self.still)
                self.assertEqual((answer['settled'], answer['wave'], answer['sub_wave'], answer['board_changed']), (True, 'same', 'same', True), answer)
                for _ in range(2):
                    self.clock.forward(8)
                    plan = self.app.plan(self.still, **word)
                    self.assertIn('plan', plan, plan)
                self.assertNotIn('unread', plan)
                answer = self.app.confirm(plan['plan'], lambda: self.still, **word)
                self.assertEqual((answer['go'], answer.get('same_pixels')), (True, True), answer)

    def test_one_capture_that_comes_two_times(self):
        """In each call: the capture counts, the same capture again does not, and a new capture of the same screen counts."""
        self.app.start(enemy_read=False)
        one = self.capture(self.still)
        self.assertIn('plan', self.app.plan(one))
        self.assertEqual(self.code(self.app.plan(one)), 'old_frame')
        plan, kept = self.app.plan(self.still)['plan'], []

        def late():
            kept.append(self.capture(self.still))
            self.clock.forward(3.2)
            return kept[0]
        self.assertEqual(self.code(self.app.confirm(plan, late)), 'capture_too_old')
        answer = self.app.confirm(plan, lambda: kept[0])
        self.assertEqual((answer['go'], self.code(answer), answer['refused']['again']), (False, 'old_frame', 'fresh_frame'))
        self.assertTrue(self.app.confirm(plan, lambda: self.still)['go'])
        plan, one = self.move(), self.capture(self.still)
        self.assertIs(self.app.result(plan, one)['settled'], False)
        self.clock.forward(1.5)
        self.assertEqual(self.code(self.app.result(plan, one)), 'old_frame')
        self.assertIs(self.app.result(plan, self.still)['settled'], True)
        arena = raw(filled(80, arena=True))   # the read step of a defender
        self.app.start()
        self.assertEqual(self.code(self.app.plan(arena)), 'read_defender')
        self.assertIn('read', self.app.read(one := self.capture(arena)))
        self.assertEqual(self.code(self.app.read(one)), 'old_frame')
        self.assertIn('read', self.app.read(arena))
        self.assertIn('plan', self.app.plan(arena))

    def test_a_live_picture_from_before_the_ticket(self):
        """It is equal to the planning picture and has a newer time stamp, but the ticket came after it: the rule of the age holds it, whatever the phone says about the age."""
        self.app.start(enemy_read=False)
        plan, early = self.app.plan(self.still)['plan'], self.capture(self.still)
        self.clock.forward(0.9)
        answer = self.app.confirm(plan, lambda: early, captured_ms_ago=0)
        self.assertEqual((answer['go'], self.code(answer)), (False, 'capture_too_old'), answer)
        self.assertIn('before its ticket', answer['refused']['text'])
        self.assertTrue(self.app.confirm(plan, lambda: self.still)['go'])

    def test_two_captures_of_one_moment_do_not_settle_the_screen(self):
        plan = self.move()
        first, second = self.capture(self.still), self.capture(self.still)   # sent 1.5 s apart, made at one moment
        self.assertIs(self.app.result(plan, first)['settled'], False)
        self.clock.forward(1.5)
        answer = self.app.result(plan, second)
        self.assertEqual((answer.get('refused'), answer.get('settled')), (None, False), answer)
        self.assertIs(self.app.result(plan, self.still)['settled'], True)

    def test_a_move_that_the_game_did_not_take(self):
        """The screen after the move is the one before it. Before this order the first picture of the watch was `old_frame`, and the move stayed open. Now it is judged, and nothing sends that move again."""
        screen = raw(filled(80))
        for mode, code in (('preview', 'same_move'), ('auto-wave', 'auto_stopped')):
            with self.subTest(mode):
                plan = self.move(mode, screen)
                self.assertIs(self.app.result(plan, screen)['settled'], False)
                self.clock.forward(1.5)
                answer = self.app.result(plan, screen)
                self.assertEqual((answer['settled'], answer['wave'], answer['board_changed']), (True, 'same', False), answer)
                self.assertEqual((answer['auto'] or {}).get('code'), 'board_same' if mode == 'auto-wave' else None)
                self.assertEqual(self.code(self.app.plan(screen)), code)

    def test_more_pictures_of_a_screen_that_does_not_show_the_enemy(self):
        """Auto-wave asks for three more, and each one is equal to the first: the refusal names the HP bar, as for a screen that moves."""
        self.app.start(mode='auto-wave')
        hidden = frame(bars=None)
        need = self.app.plan(hidden)['need']
        self.assertEqual((need['code'], need['frames']), ('bar_hidden', 3))
        self.assertEqual(self.code(self.app.plan(*[hidden] * need['frames'])), 'enemy_bar_unreadable')

    def test_without_a_time_stamp_nobody_can_tell(self):
        """The rule of review 120 stays: for a picture without a stamp, and for the first picture with one after it. (No client comes so far: a plan needs a stamp, and after one a picture without it is `no_stamp`.)"""
        plan = self.move()
        self.app.stamps, self.session.stamp = False, None
        self.assertIs(self.app.result(plan, self.still)['settled'], False)
        self.clock.forward(1.5)
        self.assertEqual(self.code(self.app.result(plan, self.still)), 'old_frame')
        self.app.stamps = True
        self.assertEqual(self.code(self.app.result(plan, self.still)), 'old_frame')
        self.assertIs(self.app.result(plan, self.still)['settled'], True)

    def test_the_same_pixels_in_another_form(self):
        """A PNG has other bytes and the same pixels. Without a time stamp the pixels alone tell it."""
        png = cv2.imencode('.png', drag.raw_frame(self.still))[1].tobytes()
        plan = self.move()
        self.app.result(plan, self.still)
        self.clock.forward(1.5)
        self.assertIs(self.app.result(plan, png)['settled'], True)
        plan = self.move()
        self.app.stamps, self.session.stamp = False, None
        self.app.result(plan, self.still)
        self.clock.forward(1.5)
        self.assertEqual(self.code(self.app.result(plan, png)), 'old_frame')


replay_session.use_main_folder_data()
SHOTS = replay_session.data_root()
RUN = SHOTS / 'tailscale-test-20261225' / 'runs' / '20261227-195649-3767'
MOVE = 'drag-gate-1798378124349568500'   # the live picture before his last judged move; `.post.raw`: the picture after it, which came six times more
PICTURES = ('t040.ref.raw', f'{MOVE}.raw', f'{MOVE}.post.raw', 't041.ref.raw')


@unittest.skipUnless(all((RUN / name).is_file() for name in PICTURES), 'the recorded session of 2026-12-27 is not on this machine')
class Owner(unittest.TestCase):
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

    def at(self, ms, name, change=False):
        """The recorded picture NAME, captured MS after the planning picture of his last judged move, by the time stamps of his phone. CHANGE: one other pixel in a corner."""
        self.clock.forward(max(0.0, 1000 + ms / 1000 - self.clock.now))
        data = (RUN / name).read_bytes()
        return taken(replay_client.another(data) if change else data, round((1000 + ms / 1000) * 1e9))

    def test_his_six_calls(self):
        """Before: `old_frame` six times. Now: five plans and a GO. Not recorded: the first of the two still pictures after his move (here: the second one with one other pixel). The GO is not played here."""
        app, after = self.service.app(), f'{MOVE}.post.raw'
        self.addCleanup(app.http.close)
        app.start(enemy_read=False, twos_stay=True, turned_runes=True)
        rules = lambda: app.post('session/rules', dict(options=self.service.bridge.options(twos_stay=True, turned_runes=True)['version'], flags={'--keep': 'd'}))   # noqa: E731
        self.assertNotIn('refused', rules())
        plan = app.plan(self.at(0, 't040.ref.raw'))['plan']
        live = self.at(7669, f'{MOVE}.raw')   # the ticket is asked for at the moment of the capture
        self.assertTrue(app.confirm(plan, lambda: live)['go'])
        self.assertIs(app.result(plan, self.at(15304, after, change=True))['settled'], False)
        answer = app.result(plan, self.at(17966, after))
        self.assertEqual((answer['settled'], answer['wave'], answer['sub_wave'], answer['board_changed']), (True, 'same', 'unknown', True), answer)
        calls = [app.plan(self.at(ms, after)) for ms in (22312, 30425, 37921)]   # Plan, three times
        self.assertNotIn('refused', rules())
        calls.append(app.plan(self.at(41815, after)))
        app.post('session/wave', dict(step='same', mode='auto-wave'))
        plan = app.plan(self.at(45603, 't041.ref.raw'))   # the one picture between them that was another one, by 214 pixels
        self.assertIn('plan', plan, plan)
        live = self.at(50531, after)
        calls.append(app.confirm(plan['plan'], lambda: live))
        app.result(plan['plan'], None, touch='not_sent')
        app.post('session/wave', dict(step='same', mode='preview'))
        calls.append(app.plan(self.at(55947, after)))
        self.assertEqual([(answer.get('refused') or {}).get('code') or ('go' if answer.get('go') else 'plan' if 'plan' in answer else answer) for answer in calls], ['plan'] * 4 + ['go', 'plan'])


if __name__ == '__main__':
    unittest.main()
