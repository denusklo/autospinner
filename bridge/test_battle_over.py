"""Work order 157 (issue #142): the end of a battle, and a rule that never goes into another battle in silence. Over HTTP with the frames of test_bridge.py (made up: no recording, no device); the text
reader is the stand-in of those tests, and here it also says WHICH pictures it was asked to read. The recorded session of 2026-12-26 is in test_battle_over_recorded.py."""
import copy
from pathlib import Path
import sys
import threading
import time
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_bridge as base  # noqa: E402  (the service, the app and the frames of the bridge tests)
import core  # noqa: E402
import drag  # noqa: E402
import numpy as np  # noqa: E402
import options  # noqa: E402
import phone_texts  # noqa: E402
import rules  # noqa: E402
import seam  # noqa: E402
import turn  # noqa: E402

raw, filled, frame, other, MODES = base.raw, base.filled, base.frame, base.other_board, base.MODES
RULE = {'--total-combos': '5+'}   # a rule about the enemy that the gallery board can meet
WORDS = (('the VICTORY banner', dict(victory=True)), ('the loading screen after the last kill', dict(settling=True, hp=None)), ('the result page', dict(result=True, hp=None)))


def blank(shade=0):
    """A capture of a screen in one colour. Every capture has the SAME bytes (no running number in a pixel), as two captures of a black screen have."""
    return bytes([shade]) * drag.RAW_BYTES


def dark(mark=1):
    """A capture of a dark screen with something on it (a reward screen): the board area is not one colour, and no board can be there."""
    out = np.full((1170, 540, 3), 18, np.uint8)
    out[640:700, 40:200] = 40 + mark
    return raw(out)


def shot(percent=80, board=None, **look):
    return raw(filled(percent, **look), board)


class Moves(base.Http):
    """A move of the app is under way in each test. The plan and the GO are real, and made ONE time for the class: each test puts that move into a session of its own. So the tests cost no search."""
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        try:
            test = cls()   # (a case without a test: only its two helpers `go` and `app` are used)
            test.app = cls.service.app()
            test.app.start()
            test.go(shot(), shot())
            cls.move, cls.touch_ms = cls.service.bridge.session.move, test.app.touch_ms
            test.app.http.close()
        except BaseException:
            cls.tearDownClass()
            raise

    def setUp(self):
        super().setUp()
        self.read = []   # the pictures that the text reader was asked to read, in their order
        self.ready = threading.Event()   # the reader answers when this is set (a reading takes 3 to 5 s on a PC)
        self.ready.set()

        def scan(picture, _reader):
            self.read.append(picture)
            self.assertTrue(self.ready.wait(60))
            said = type(self).screen
            return dict(base.SCREEN, **(said(picture) if callable(said) else said))
        patched = patch.object(turn, 'scan', scan)
        patched.start()
        self.addCleanup(patched.stop)
        self.addCleanup(self.ready.set)

    def moved(self, mode='preview', flags=None):
        """A session in MODE whose wave has the rules FLAGS, with a move that was just played. Returns the ID of its plan."""
        type(self).screen = {}
        self.app.start(mode=mode, flags=flags or {})
        s = self.session
        move = dict(copy.copy(self.move), at=self.clock.monotonic(), gate=s.folder / self.move['gate'].name, seen=None, seen_stamp=None, looks=0, unread=None, reading=None, gone=False)
        self.app.touch_ms = self.touch_ms
        s.move, s.met = move, move['frame']
        return move['id']

    def after(self, plan, picture, wait=2.0):   # noqa: D401  (not the two frames of `Http.after`: one)
        """The answer for one more capture, WAIT seconds later. A reading that can end has ended before the next one."""
        self.clock.forward(wait)
        answer = self.app.result(plan, picture)
        text = self.session.text
        while self.ready.is_set() and text is not None and not text.done():
            time.sleep(0.005)
        return answer

    @property
    def asked(self):
        """The code of the wave step for which the service holds every plan, or None: it holds none."""
        step = self.session.need_step
        return step.code if step else None

    def waits(self, answer, phone):
        self.assertNotIn('refused', answer)   # the picture is judged
        self.assertEqual((answer['settled'], answer['again_ms'], answer['again']['code'], answer['again']['phone']), (False, 1050, 'board_moves', phone), answer)
        self.assertNotIn('battle_over', answer)

    def over(self, answer, mode='preview'):
        """ANSWER says that the battle is over, and no plan comes in either mode before the wave step."""
        self.assertEqual((answer.get('battle_over'), answer['wave'], answer['sub_wave'], self.asked, self.session.kept, self.session.move), (True, 'unknown', 'unknown', 'battle_over', {}, None), answer)
        if mode == 'auto-wave':
            self.assertEqual((answer['auto']['may_continue'], answer['auto']['code'], answer['auto']['phone']), (False, 'battle_over', phone_texts.LATER['battle_over']), answer)
        for picture in (shot(60, other()), frame(other(), bars='one_a100', art=200)):   # the old board, and the board of another battle
            refused = self.app.plan(picture)['refused']
            self.assertEqual((refused['code'], refused['phone'], refused['again'], refused['cells']), ('battle_over', phone_texts.LATER['battle_over'], 'look', []), refused)
        self.assertIsNone(self.session.plan)

    def open(self, answer):
        """ANSWER judged the move, and it is NOT the end of the battle: the question `which enemy is it` stays."""
        self.assertEqual((answer.get('battle_over'), answer['wave'], self.asked), (False, 'unknown', 'wave_unsure'), answer)


class TheEnd(Moves):
    def test_a_black_screen_after_the_last_move_ends_the_battle(self):
        """2026-12-26, 12:32: VICTORY, then a picture in one colour. The service refused that picture (`bad_frame`), the app showed `The picture could not be read` with Plan and Auto alive, and the
        reading of VICTORY had no way to the app."""
        for mode in MODES:
            for name, words in WORDS:
                with self.subTest((mode, name)):
                    plan = self.moved(mode, RULE)
                    type(self).screen = words
                    self.waits(self.after(plan, frame(other(), bars=None)), 'The board still moves.')
                    self.assertEqual(self.read, [])   # a screen that moves for less than 6 s is not read
                    self.waits(self.after(plan, blank()), phone_texts.NO_BOARD)   # no refusal: the picture is judged
                    self.assertEqual(len(self.read), 1)
                    self.over(self.after(plan, blank()), mode)   # the same bytes once more are a new capture: the time stamp says so
                    self.read.clear()

    def test_the_rules_of_the_battle_end_with_the_step_to_the_next_one(self):
        plan = self.moved(flags=RULE)
        type(self).screen = dict(victory=True)
        self.after(plan, blank())
        self.after(plan, dark())
        answer = self.after(plan, dark(2))
        self.assertEqual((answer['battle_over'], answer['rules_now']), (True, dict(line='total 5+', open=True)), answer)   # never dropped in silence: to check, as after each sign
        said = self.app.rules(RULE)
        self.assertEqual((said['refused']['code'], said['refused']['phone'], self.session.flags), ('wave_step', phone_texts.LATER['battle_over'], RULE), said)   # not before the step
        stepped = self.app.post('session/wave', dict(step='next'))
        self.assertEqual((stepped['wave'], stepped['flags'], stepped['rules_now']), (2, {}, dict(line='plain', open=False)), stepped)
        self.assertIsNone(self.session.need_step)

    def test_the_word_still_this_wave_does_not_open_the_way(self):
        """Review 157, M1: a step `same` made the service forget the end. The owner says it with Auto and Yes (as on 2026-12-26, 13:30:43), and Auto then played in the next battle: with no rule or with
        `total most` nothing else held it. Also after an answer that was lost: then the client does not know that the battle is over."""
        for mode in MODES:
            for flags in ({}, {'--total-combos': 'max'}, {'--move-time-ms': '4000'}, RULE):
                with self.subTest((mode, flags)):
                    plan = self.moved(mode, flags)
                    type(self).screen = dict(victory=True)
                    self.after(plan, dark(), 7)
                    self.over(self.after(plan, dark(2)), mode)
                    self.assertEqual(self.app.result(plan, dark(3))['refused']['code'], 'plan_gone')   # what a client gets that lost the answer
                    type(self).screen = {}
                    for body in (dict(step='same'), dict(step='same', mode='auto-wave', icon_read='unknown'), dict(step='same', flags=RULE)):
                        said = self.app.post('session/wave', body)
                        self.assertEqual((said.get('refused') or {}).get('code'), 'battle_over', said)
                        self.assertEqual((said['refused']['phone'], self.asked, self.session.wave, self.session.flags), (phone_texts.LATER['battle_over'], 'battle_over', 1, flags), said)
                        self.assertNotIn('plan', self.app.plan(frame(other(), bars='one_a100', art=200)))
                    self.assertEqual(self.app.post('session/wave', dict(step='next', mode='auto-wave', icon_read='unknown'))['rules_now'], dict(line='plain', open=False))
                    self.assertIsNone(self.asked)

    def test_in_the_arena_the_read_of_the_next_defender_leads_on(self):
        self.app.start(arena=True)
        self.session.need_step = core.Why('battle_over', 'the battle is over')
        self.assertEqual(self.app.post('session/wave', dict(step='same'))['refused']['code'], 'battle_over')
        self.assertIn('read', self.app.read(raw(filled(80, arena=True))))
        self.assertIsNone(self.asked)

    def test_the_last_picture_with_a_board_is_read_first(self):
        """The banner of a stage is the last picture with a board (022b of the recorded session; its board is not dark). A reading takes longer than the time between two pictures, so the newest one
        waits and is read when the screen goes dark. Before, the service read every third picture: in the second battle of that day none with the banner."""
        plan = self.moved()
        pictures = [frame(other(n), bars=None, art=60 + 20 * n) for n in range(1, 5)]
        banner = drag.raw_frame(pictures[-1])
        type(self).screen = lambda picture: dict(victory=bool(np.array_equal(picture, banner)))
        self.ready.clear()   # the first reading runs through all of this
        for n, picture in enumerate(pictures):
            self.waits(self.after(plan, picture, 7 if n == 0 else 2), 'The board still moves.')
        self.waits(self.after(plan, blank()), phone_texts.NO_BOARD)
        self.assertEqual(len(self.read), 1)   # one at a time: the first picture
        self.ready.set()
        while not self.session.text.done():
            time.sleep(0.005)
        self.waits(self.after(plan, dark()), phone_texts.NO_BOARD)   # that reading says nothing; now the banner is read, not the dark picture
        self.assertTrue(np.array_equal(self.read[1], banner))
        self.over(self.after(plan, dark(2)))
        self.assertEqual(len(self.read), 2)

    def test_the_picture_that_is_judged_can_show_the_next_battle(self):
        """2026-12-26, 12:35:20: the reading of VICTORY came with the first picture of the next stage. The end of the battle is the answer, whatever that picture says about the wave."""
        plan = self.moved(flags=RULE)
        type(self).screen = dict(victory=True)
        self.after(plan, blank())
        self.after(plan, dark())
        answer = self.after(plan, frame(other(), bars='one_a100', art=200), 170)
        self.assertEqual((answer['battle_over'], self.asked), (True, 'battle_over'), answer)
        self.assertEqual(self.app.plan(frame(other(), bars='one_a100', art=200))['refused']['code'], 'battle_over')


class NoWord(Moves):
    """Screens after a move for which the text reader has no word. Of 969 recorded frames after a move 50 have a dark board: the reader names the end on 43, and by this rule on 6 more (a VICTORY behind
    a star, a result page without its keys, a reward screen, three times GAME OVER). The last one is the window of a revival."""

    def at_the_decision(self, words, picture=None, before=()):
        """The answer 31 s after a move that ends on PICTURE (a dark screen), about which the reader says WORDS. BEFORE: the pictures that came first, with the words about them."""
        plan = self.moved()
        for said, one in before:
            type(self).screen = said
            self.after(plan, one)
            self.after(plan, blank())   # its reading has ended here
        type(self).screen = words
        answer = self.after(plan, (picture or dark)(), 2)
        self.assertIn('again_ms', answer, answer)   # not before the decision: a dark screen can pass
        return self.after(plan, (picture or dark)(), 31)

    def test_a_dark_screen_that_stays_is_the_end(self):
        for name, words, picture in (('a reward screen', dict(hp=None), dark), ('a black screen', dict(warnings=None, hp=None), blank), ('the banner behind an effect', {}, dark),
                                     ('GAME OVER on the free stage', dict(preview='busy', hp=(0, 1000)), dark)):
            with self.subTest(name):
                answer = self.at_the_decision(words, picture)
                self.over(answer)
                self.assertIn(answer['screen'], ('other', '?'))

    def test_what_is_not_the_end(self):
        """Each of these leaves the battle open, and the user says which enemy stands there."""
        bright = lambda: frame(other(), bars=None)   # noqa: E731
        veiled = lambda: shot(60, base.PLAIN // 4)   # noqa: E731  (a skill of the enemy darkens the board: his HP bar still stands there)
        for name, words, picture in (('the banner of the next wave', dict(transition=True), dark), ('a dialog over a dark board', dict(dialog=['ok'], hp=None), dark), ('a window of the free stage', dict(preview='busy'), dark),
                                     ('a window of the free stage without the HP', dict(preview='busy', hp=None), dark), ('a board whose team HP cannot be read', dict(hp=None), bright), ('a battle screen', {}, bright), ('a dark board below a living enemy', {}, veiled), ('the same without the HP', dict(hp=None), veiled)):
            with self.subTest(name):
                if name.startswith('a dialog'):   # a dialog ends the watch at once, as before
                    plan = self.moved()
                    type(self).screen = words
                    self.after(plan, picture(), 7)
                    self.open(self.after(plan, picture()))
                else:
                    self.open(self.at_the_decision(words, picture))
        # one bright colour over the board, below the same enemy with less HP: before, `bad_frame`. It is judged now, and it is no proof of the same wave (the pictures alone would say it)
        answer = self.at_the_decision({}, lambda: shot(60, np.full_like(base.PLAIN, 255)))
        self.open(answer)
        self.assertEqual((answer['screen'], answer['sub_wave'], answer['why'][0], self.app.plan(shot(60, other()))['refused']['code']), ('battle', 'unknown', 'wave unknown: no board is on the screen', 'wave_unsure'))
        with patch.object(seam.selection_prompt, 'read', return_value=type('Prompt', (), dict(state='prompt'))()):   # the choice of a skill over barred runes is dark too, and the battle goes on
            self.open(self.at_the_decision(dict(hp=None)))

    def test_a_menu_or_a_window_after_a_dark_screen_is_no_battle_either(self):
        gone = (dict(hp=None), dark())
        for name, words, picture in (('a menu', dict(hp=None), lambda: frame(other(), bars=None, art=90)), ('a window with a key', dict(dialog=['ok'], hp=None), lambda: frame(other(), bars=None, art=90))):
            with self.subTest(name):
                plan = self.moved()
                type(self).screen = gone[0]
                self.after(plan, dark())
                self.after(plan, blank())
                type(self).screen = words
                self.over(self.after(plan, picture(), 31))
        plan = self.moved()   # but a battle screen after it is judged by its pictures, as each battle screen
        type(self).screen = gone[0]
        self.after(plan, dark())
        self.after(plan, blank())
        type(self).screen = {}
        self.open(self.after(plan, frame(other(), bars=None), 31))


class TheOtherCalls(Moves):
    def test_a_flat_picture_is_judged_after_a_move_only(self):
        plan = self.moved()
        for shade in (0, 255):   # a black and a white screen
            self.waits(self.after(plan, blank(shade)), phone_texts.NO_BOARD)
        self.app.start()
        for call in (lambda: self.app.plan(blank()), lambda: self.app.read(blank(255))):
            refused = call()['refused']
            self.assertEqual((refused['code'], refused['text']), ('bad_frame', 'Frame refused: the board area of the frame is one flat colour. No touch.'))
        plan = self.moved()
        self.assertEqual(self.app.result(plan, base.cv2.imencode('.png', np.zeros((1170, 540, 3), np.uint8))[1].tobytes())['refused']['code'], 'bad_frame')   # not a picture of the recorder

    def test_the_same_picture_again_is_an_old_one_but_for_a_dark_screen_after_a_move(self):
        plan = self.moved()
        bright = frame(other(), bars=None)
        self.after(plan, bright)
        self.assertEqual(self.after(plan, bright)['refused']['code'], 'old_frame')   # a picture with a board: as before
        plan, one = self.moved(), dark()
        self.after(plan, one)
        self.assertNotIn('refused', self.after(plan, one))
        self.assertEqual(self.app.plan(one)['refused']['code'], 'old_frame')   # in each other call
        plan = self.moved()
        self.app.stamps = False   # without a time stamp nobody knows that it is a new capture
        self.assertNotIn('refused', self.after(plan, blank()))
        self.assertEqual(self.after(plan, blank())['refused']['code'], 'old_frame')

    def test_the_reading_beside_the_next_plan_ends_the_battle_in_both_modes(self):
        """Review 138, R2-L4: the pictures after the move say `the same wave`, and the text says that the battle is over. Before, preview gave the next plan and its GO, with a warning."""
        for mode in MODES:
            with self.subTest(mode):
                self.auto() if mode == 'auto-wave' else self.app.start()
                plan = self.go(shot(), shot())
                type(self).screen = dict(victory=True)
                self.clock.forward(2)
                self.assertFalse(self.app.result(plan, after := shot(60, other()))['settled'])
                self.clock.forward(1.5)
                answer = self.app.result(plan, base.again(after))
                self.assertEqual((answer['wave'], answer['sub_wave'], 'battle_over' in answer), ('same', 'same', False), answer)
                refused = self.app.plan(frame=answer['frame_ids'][-1])
                self.assertNotIn('plan', refused)
                self.assertEqual((refused['refused']['code'], refused['refused']['phone'], self.asked, self.session.plan), ('battle_over', phone_texts.LATER['battle_over'], 'battle_over', None), refused)
                self.assertEqual(self.app.plan(shot(60, other()))['refused']['code'], 'battle_over')
                type(self).screen = {}
                self.assertIn('plan', self.app.plan(shot(60, other()), wave_step=dict(step='next', icon_read='unknown')))


class Carried(base.Http):
    """A battle that ended where the service did not see it: the last move by hand, a skill, a folded overlay. The owner stands in another stage with the rules of the battle before. On 667 recorded
    pairs of planning frames the rule sees another enemy on 286 of 339 real changes, and on 5 of 301 pairs of one enemy (there the owner looks at his rules one time too often)."""
    WARNING = 'the rules of this wave are to check (total 5+): the enemy may be another one, or in another phase, since they were set'

    def new(self, percent=100):
        return frame(other(), bars='one_a100', art=200) if percent == 100 else shot(percent, other(), art=200)

    def test_preview_says_that_the_rules_are_to_check(self):
        self.app.start()
        self.app.rules(RULE)
        self.assertEqual(self.app.plan(shot(100))['rules_now'], dict(line='total 5+', open=False))
        plan = self.app.plan(self.new())   # another stage
        self.assertEqual((plan['warnings'][0], plan['rules_now']), (self.WARNING, dict(line='total 5+', open=True)), plan)
        self.assertEqual(self.session.flags, RULE)   # never dropped in silence
        self.assertIn('another enemy than the last frame of this wave', self.session.rules_sign)
        self.assertEqual(self.app.rules(RULE)['rules_now'], dict(line='total 5+', open=False))   # the user looked at them
        self.assertEqual(self.app.plan(self.new())['rules_now'], dict(line='total 5+', open=False))   # and now they are for the enemy that stands there
        self.assertEqual(self.app.plan(shot(100))['rules_now']['open'], True)
        self.app.rules(RULE)   # said while the next enemy stands there already, before a picture of it came: they are for that one, and not to check again
        self.assertEqual(self.app.plan(self.new())['rules_now'], dict(line='total 5+', open=False))

    def test_auto_wave_does_not_play_with_them(self):
        """The tap on Auto is the step `same`: the word of the user that it is still this wave. He can have said it in another stage."""
        self.app.start()
        self.app.rules(RULE)
        self.app.plan(shot(100))
        self.app.post('session/wave', dict(step='same', mode='auto-wave', icon_read='unknown'))
        answer = self.app.plan(self.new())
        self.assertNotIn('plan', answer)
        self.assertEqual((answer['refused']['code'], answer['auto']['may_continue'], self.session.plan), ('rules_check', False, None), answer)

    def test_the_same_enemy_a_picture_that_is_not_clear_and_a_wave_without_such_a_rule_say_nothing(self):
        for name, flags, pictures in (('the same enemy', RULE, [shot(100), shot(60), shot(60, other())]), ('a damaged bar with another picture is not clear', RULE, [shot(100), self.new(60)]),
                                      ('a plain wave', {}, [shot(100), self.new()]), ('a rule about the path only', {'--move-time-ms': '4000'}, [shot(100), self.new()]),
                                      ('as many combos as possible (work order 158: right for each enemy)', {'--total-combos': 'max'}, [shot(100), self.new()])):
            with self.subTest(name):
                self.app.start()
                self.assertEqual(self.app.rules(flags)['flags'], flags)   # the set counts
                for picture in pictures:
                    self.assertEqual(self.app.plan(picture)['rules_now']['open'], False)
                self.assertIsNone(self.session.rules_sign)
        self.app.post('session/wave', dict(step='next'))
        self.app.rules(RULE)
        self.assertEqual(self.app.plan(shot(100))['rules_now']['open'], False)   # each wave begins with its own enemy


class Texts(unittest.TestCase):
    def test_the_short_texts(self):
        for text in (phone_texts.LATER['battle_over'], phone_texts.NO_BOARD):
            self.assertLessEqual(len(text), 90)
            self.assertRegex(text, r'^[A-Z].*[.?]$')
            self.assertNotRegex(text, r'\.py|\.sh|--|RUN|HAND\b|[_{}`\n]')
        self.assertIn('The battle is over.', phone_texts.LATER['battle_over'])
        self.assertIn('tap Next wave', phone_texts.LATER['battle_over'])
        self.assertEqual(core.phone_text('battle_over'), phone_texts.LATER['battle_over'])

    def test_a_dark_picture_is_the_one_of_the_status_line(self):
        for picture, word in ((blank(), 'flat'), (blank(255), 'flat'), (dark(), 'dark'), (shot(), ''), (frame(base.PLAIN // 4), 'dark')):
            self.assertEqual(core.Bridge._bare(drag.raw_frame(picture)), word)
        self.assertFalse(options.enemy({}))
        self.assertTrue(rules.readable(rules.bars(filled(80))))


if __name__ == '__main__':
    unittest.main()
