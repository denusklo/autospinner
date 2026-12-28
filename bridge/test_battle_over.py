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
import bar_ends  # noqa: E402
import core  # noqa: E402
import drag  # noqa: E402
import numpy as np  # noqa: E402
import options  # noqa: E402
import phone_texts  # noqa: E402
import rules  # noqa: E402
import screen  # noqa: E402  (a tool: it finds the name of a card in the words of its page)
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


class Started(base.Http):
    """Each session of the class starts with the fields SWITCH too. With OFF a class plays all its scenes again with Enemy read OFF (review 159, L1): the end of a battle holds as with ON."""
    SWITCH = {}
    OFF = dict(enemy_read=False)

    def setUp(self):
        super().setUp()
        start = self.app.start
        self.app.start = lambda **fields: start(**{**self.SWITCH, **fields})


class Moves(Started):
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

    def moved(self, mode='preview', flags=None, **start):
        """A session in MODE whose wave has the rules FLAGS, with a move that was just played. Returns the ID of its plan."""
        type(self).screen = {}
        self.app.start(mode=mode, flags=flags or {}, **start)
        s = self.session
        move = dict(copy.copy(self.move), at=self.clock.monotonic(), gate=s.folder / self.move['gate'].name, seen=None, seen_stamp=None, looks=0, unread=None, reading=None, gone=False)
        self.app.touch_ms = self.touch_ms
        s.move, s.met = move, move['plan']['frame']
        return move['id']

    def after(self, plan, picture, wait=2.0):   # noqa: D401  (not the two frames of `Http.after`: one)
        """The answer for one more capture, WAIT seconds later. A reading that can end has ended before the next one."""
        self.clock.forward(wait)
        answer = self.app.result(plan, picture)
        self.reads()
        return answer

    def reads(self):
        """Waits until the reading that runs beside the answers has ended, when it can end. It is a thread of its own: on a busy machine it has not begun when the answer is there (issue #186)."""
        text = self.session.text
        while self.ready.is_set() and text is not None and not text.done():
            time.sleep(0.005)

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

    def test_the_rules_that_the_read_of_the_next_defender_keeps(self):
        """Issue #152, L9: that step is a `same`, so `total most` or a rule about the path of the battle before still counts. The first plan after it says so, one time. The other rules are to check: they have their own line."""
        most, line = {'--total-combos': 'max'}, phone_texts.OLD_RULES.format('total most')
        for flags, sign, said in ((most, None, [line]), ({}, None, []), (RULE, None, [phone_texts.OLD_RULES.format('total 5+')]), (RULE, 'made up', [])):
            with self.subTest((flags, sign)):
                self.app.start(arena=True, flags=flags)
                self.session.need_step, self.session.rules_sign = core.Why('battle_over', 'the battle is over'), sign
                self.assertIn('read', self.app.read(raw(filled(80, arena=True))))
                plans = [self.app.plan(raw(filled(80 - n, arena=True))) for n in range(2)]
                self.assertEqual([[text for text in plan['warnings'] if text.startswith('The battle before')] for plan in plans], [said, []], plans)
                self.assertEqual([plan['rules_now']['open'] for plan in plans], [sign is not None] * 2)
        self.app.start(arena=True, flags=most)   # a read inside the battle
        self.app.read(raw(filled(80, arena=True)))
        self.assertNotIn(line, self.app.plan(raw(filled(80, arena=True)))['warnings'])

    def test_the_team_hp_of_the_battle_before(self):
        """Issue #152, L2: the first move of a battle is compared with the team HP at the end of the battle before, which can be the one of another team. The stop stays, but it does not say any more that the hit was
        hard. In the same battle it does."""
        for ended, words in ((True, phone_texts.HP_BEFORE), (False, phone_texts.STOPS['hard_hit'])):
            with self.subTest(ended):
                self.app.start(mode='auto-wave')
                self.session.last_hp = (900, 1000)
                self.session.need_step = core.Why('battle_over', 'the battle is over') if ended else None
                self.app.post('session/wave', dict(step='next', mode='auto-wave', icon_read='unknown'))
                plan = self.go(shot(80), shot(80))
                type(self).screen = dict(hp=(450, 1000))
                refused = self.app.plan(frame=self.judged(plan, shot(60, other()))['frame_ids'][-1])
                self.assertEqual((refused['refused']['code'], refused['refused']['phone'], refused['auto']['may_continue'], refused['auto']['phone']), ('auto_stopped', words, False, words), refused)
                self.assertEqual('the battle before' in refused['refused']['text'], ended)
                self.assertEqual((self.session.last_hp, self.session.hp_before), ((450, 1000), False))   # the next move is compared with this one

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
        for mode in MODES:
            with self.subTest(mode):
                plan = self.moved(mode, RULE)
                type(self).screen = dict(victory=True)
                self.after(plan, blank())
                self.after(plan, dark())
                answer = self.after(plan, frame(other(), bars='one_a100', art=200), 170)
                self.assertEqual((answer['battle_over'], self.asked, (answer['auto'] or {}).get('code')), (True, 'battle_over', 'battle_over' if mode == 'auto-wave' else None), answer)   # the end, and not `wave_changed` (issue #152, L6)
                self.assertEqual(self.app.plan(frame(other(), bars='one_a100', art=200))['refused']['code'], 'battle_over')

    def test_the_loading_screen_waits_for_the_reader(self):
        """Issue #152, REL2-L1: after a win with a new card the game shows its loading screen (the reader has the word) and then the page of the card (no word: a question). A reading takes 3 to 5 s. While it reads an
        older picture, nobody kept the loading screen, and the answer was `The enemy is not clear`: with a wrong Yes the old strategy counts in the next battle. (A dark board below the enemy is no such screen.)"""
        page = dict(hp=None, card_name='made up')
        for mode in MODES:
            with self.subTest(mode):
                plan, loading = self.moved(mode, RULE), dark()
                said = lambda picture: dict(settling=True, hp=None) if np.array_equal(picture, drag.raw_frame(loading)) else page if core.Bridge._bare(picture) else {}   # noqa: B023, E731
                type(self).screen = staticmethod(said)
                self.ready.clear()   # the reading of a plain board runs through the next two pictures
                for picture, wait in ((frame(other(), bars=None), 7), (shot(5, base.PLAIN // 4), 3), (loading, 3), (dark(2), 3)):
                    self.after(plan, picture, wait)
                self.assertEqual(len(self.read), 1)
                self.ready.set()
                while not self.session.text.done():
                    time.sleep(0.005)
                self.waits(self.after(plan, dark(2), 3), phone_texts.NO_BOARD)   # now the loading screen is read, and not the page
                self.over(self.after(plan, dark(2), 3), mode)
                self.assertEqual(len(self.read), 2)
                self.read.clear()
        for name, board in (('a board', lambda: frame(other(2), bars=None)), ('a dark board below the enemy', lambda: shot(5, base.PLAIN // 4))):   # after a dark picture: the battle goes on, and nothing waits any more
            with self.subTest(name):
                plan = self.moved()
                self.ready.clear()
                for picture, wait in ((frame(other(), bars=None), 7), (dark(), 3), (board(), 3)):
                    self.after(plan, picture, wait)
                self.assertIsNone(self.session.move['dark'])
                self.ready.set()

    def test_a_banner_before_a_bright_page_is_read_at_the_decision(self):
        """Issue #152, L4: VICTORY, then a bright page that stands still. The page is judged when it has settled, and nobody had read the banner before it: the answer was the question about the enemy."""
        for name, word, over in (('VICTORY', dict(victory=True), True), ('a picture of the move', {}, False)):
            for mode in MODES:
                with self.subTest((name, mode)):
                    plan, banner, page = self.moved(mode), frame(other(2), bars=None, art=60), frame(other(), bars=None, art=90)
                    type(self).screen = staticmethod(lambda picture: word if np.array_equal(picture, drag.raw_frame(banner)) else dict(hp=None))   # noqa: B023
                    self.waits(self.after(plan, banner), 'The board still moves.')
                    answer = self.judged(plan, page)
                    self.over(answer, mode) if over else self.open(answer)
                    self.assertEqual(len(self.read), 2)   # the page and the picture before it, each one time
                    self.read.clear()
        for first, second, wave in ((frame(other(2), bars=None, art=60), shot(60, other()), 'same'), (shot(60, other(2)), frame(other(), bars=None, art=90), 'unknown')):
            plan = self.moved()   # an enemy stands on one of the two pictures: only the judged one is read
            type(self).screen = dict(hp=None)
            self.after(plan, first)
            self.assertEqual(self.judged(plan, second)['wave'], wave)
            self.reads()
            self.assertEqual(len(self.read), 1)
            self.read.clear()


class TheEndOff(TheEnd):
    SWITCH = Started.OFF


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
        for name, words, picture in (('the team HP cannot be read', dict(hp=None), lambda: shot(60, other())), ('its board is dark at rest', {}, lambda: shot(60, base.PLAIN // 4))):
            with self.subTest(name):   # issue #152, L1: an enemy stands there. The runes that fly up are a dark picture without a word too
                plan = self.moved()
                type(self).screen = gone[0]
                self.after(plan, dark())
                self.after(plan, blank())
                type(self).screen = words
                self.open(self.after(plan, picture(), 31))
        plan = self.moved()   # but a battle screen after it is judged by its pictures, as each battle screen
        type(self).screen = gone[0]
        self.after(plan, dark())
        self.after(plan, blank())
        type(self).screen = {}
        self.open(self.after(plan, frame(other(), bars=None), 31))


    def test_the_page_of_a_card_alone_is_a_question(self):
        """Work order 162 (2026-12-26, 21:59): a dark page without a board, without an HP bar and without a word of the end. After some wins the game shows it for the card that was won, and its loading screen
        comes before it. A page that the owner opened in a battle ended that battle 30 s after the move: the next plan and `still this wave` were refused, and the rules went away. The words are made up."""
        page = dict(hp=None, card_name=screen.parse([('貴族伊莉莎白', .99, 380, 50), ('生命力', .99, 130, 950), ('SLv.1', .99, 950, 1200)], [], [])['card_name'])
        self.assertTrue(page['card_name'])
        for mode in MODES:
            with self.subTest(mode):
                plan = self.moved(mode, RULE)
                type(self).screen = page
                self.after(plan, dark())
                self.open(self.after(plan, dark(2), 31))
                self.assertEqual((self.app.plan(shot(60, other()))['refused']['code'], self.app.post('session/wave', dict(step='same'))['flags']), ('wave_unsure', RULE))   # the owner says it, and his rules stay
                plan = self.moved(mode, RULE)   # the order of a win: the word of the loading screen counts for the page after it
                type(self).screen = dict(settling=True, hp=None)
                self.after(plan, dark())
                type(self).screen = page
                self.over(self.after(plan, dark(2)), mode)


    def test_a_dark_board_below_an_enemy_is_a_board(self):
        """Issue #152, L4: on a wave whose board is dark at rest the bar said for 30 s that no board is on the screen."""
        plan = self.moved()
        self.waits(self.after(plan, shot(60, base.PLAIN // 4)), 'The board still moves.')
        self.waits(self.after(plan, dark()), phone_texts.NO_BOARD)


class NoWordOff(NoWord):
    SWITCH = Started.OFF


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

    def test_a_capture_that_comes_again_is_an_old_one_and_a_screen_that_stands_still_is_not(self):
        """Until work order 176 a new capture with equal pixels was a new picture only in `result`, and only for a screen without a board."""
        for picture in (frame(other(), bars=None), dark(), blank()):
            plan, one = self.moved(), self.capture(picture)
            self.assertNotIn('refused', self.after(plan, one))
            self.assertEqual(self.after(plan, one)['refused']['code'], 'old_frame')
            self.assertNotIn('refused', self.after(plan, picture))
        plan = self.moved()
        self.app.stamps = False   # without a time stamp nobody knows that it is a new capture
        self.assertNotIn('refused', self.after(plan, blank()))
        self.assertEqual(self.after(plan, blank())['refused']['code'], 'old_frame')

    def test_a_move_that_a_replay_puts_in_has_what_a_real_move_has(self):
        """Review 159, L6: order 157 gave a move three keys more, and auto_stops.py, which puts recorded moves into a session by itself, got the status 500 at each of them."""
        import auto_stops
        self.app.start()
        plan, self.app.touch_ms = auto_stops.by_hand(self.service, drag.raw_frame(shot()), False), 1040
        self.assertEqual(set(self.session.move), set(self.move))
        for move in (self.move, self.session.move):   # and nothing of the watch before its first picture (`self.move`: a real GO; issue #152, L6)
            self.assertEqual([move[key] for key in ('seen', 'unread', 'reading', 'gone', 'dark', 'prior', 'looks')], [None, None, None, False, None, None, 0])
        self.waits(self.after(plan, shot(60, other())), 'The board still moves.')
        answer = self.after(plan, shot(60, other()))
        self.assertEqual((answer['wave'], answer['sub_wave'], answer['settled']), ('same', 'same', True), answer)

    def test_a_plan_without_the_judgement_of_the_move(self):
        """Issue #152, L5 (no app does it): the watch had begun to read a picture, and a plan came in the place of the next result. That was status 400."""
        for words, code in ((dict(victory=True), 'battle_over'), ({}, None)):
            with self.subTest(code):
                plan = self.moved()
                type(self).screen = words
                self.waits(self.after(plan, dark()), phone_texts.NO_BOARD)
                answer = self.app.plan(shot(60, other()))
                self.assertEqual(((answer.get('refused') or {}).get('code'), 'plan' in answer, self.asked, self.session.text), (code, code is None, code, None), answer)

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


class TheOtherCallsOff(TheOtherCalls):
    SWITCH = Started.OFF


class Carried(Started):
    """A battle that ended where the service did not see it: the last move by hand, a skill, a folded overlay. The owner stands in another stage with the rules of the battle before. On 667 recorded
    pairs of planning frames the rule sees another enemy on 286 of 339 real changes, and on 5 of 301 pairs of one enemy (there the owner looks at his rules one time too often)."""
    WARNING = 'rules to check (total 5+): the enemy may have changed'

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

    def test_an_hp_bar_that_ended_by_hand(self):
        """Issue #138, L2: a rule is the word about ONE phase. He taps Stop, plays by hand, and the next bar of the same enemy (or the same enemy again) stands there with a full bar. The picture says it: before, only a
        clear change of the enemy did."""
        self.app.start()
        self.app.rules(RULE)
        self.assertEqual(self.app.plan(shot(60))['rules_now']['open'], False)
        for percent in (40, 0, 0):   # he played by hand, and the bar is lower: the same enemy in the same phase, also with a rest of HP that the bar does not show
            self.assertEqual(self.app.plan(shot(percent, other()))['rules_now']['open'], False, percent)
        self.app.post('session/wave', dict(step='same', mode='auto-wave', icon_read='unknown'))
        answer = self.app.plan(shot(100, other(2)))
        self.assertEqual((answer['refused']['code'], answer['rules_now']['open'], self.session.rules_sign), ('rules_check', True, 'an enemy HP bar ended since the last frame of this wave: an enemy HP bar is full again'), answer)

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


    def test_a_picture_that_is_not_clear_does_not_take_the_place_of_the_enemy(self):
        """Issue #152, L3: the second picture shows the new enemy with a damaged bar (not clear), the third one the same enemy with a full bar. It was compared with the second one alone: `the same enemy`. Now with both,
        so an enemy that is another one than on the picture before still counts too."""
        for third, name in ((self.new, 'the new enemy again'), (lambda: shot(100), 'another one than on the picture before')):
            with self.subTest(name):
                self.app.start()
                self.app.rules(RULE)
                self.assertEqual([self.app.plan(picture())['rules_now']['open'] for picture in (lambda: shot(100), lambda: self.new(60), third)], [False, False, True])
        self.assertIsNone(self.app.rules(RULE).get('refused'))
        self.assertIsNone(self.session.unclear)   # the rules are for the enemy that stands there now

    def test_the_judged_picture_is_the_enemy_of_the_wave(self):
        """Issue #152, L6: the enemy moves a little on each picture. The next planning picture is compared with the judged one, and not with the one before the move."""
        def moved(percent, rows, board=None):
            out = filled(percent).copy()
            out[150:150 + 21 * rows] = 230   # ROWS of the 14 rows of the enemy picture (2: a share of 0.14, 4: 0.29)
            return raw(out, board)
        self.app.start()
        self.app.rules(RULE)
        answer = self.judged(self.go(moved(100, 0), moved(100, 0)), moved(97, 2, other()))
        self.assertEqual((answer['wave'], answer['sub_wave'], answer['rules_now']['open']), ('same', 'same', False), answer)
        self.assertEqual(self.app.plan(moved(97, 4, other()))['rules_now']['open'], False)

    def test_a_heart_in_front_of_one_end_of_the_bar_is_no_other_enemy(self):
        """Issue #152, L3: the bar at another place with the same picture was a sign for the rules, 4 times in the 82 pairs of pictures of the owner. The service asks for another picture first (as in auto-wave: issue
        #130). When the heart stays, the sign comes as before."""
        self.app.start()
        self.app.rules(RULE)
        for pictures in ((base.heart(), base.heart(False), base.heart()), (base.heart(False), base.heart(), base.heart())):   # the first picture of the wave, and one that is compared with it
            need = self.app.plan(base.heart())
            self.assertEqual((need['need']['code'], need['rules_now']['open']), ('bar_hidden', False), need)
            answer = self.app.plan(*pictures)
            self.assertEqual(('plan' in answer, answer['rules_now']['open']), (True, False), answer)
        self.assertIn('need', self.app.plan(base.heart()))
        self.assertEqual(self.app.plan(*(base.heart() for _ in range(3)))['rules_now']['open'], True)

    def enemy(self, new=False, front='', pair=0):
        """A planning picture with recorded HP bars (golden/bars-old-new.png, only the rows of the bars): the old enemy or the NEW one of the change PAIR (gods-night/b m36 to m37, m137 to m138), under two
        made-up pictures. FRONT: a sign stands in front of the bars. `bar`: nothing of them can be seen. `number`: only their last part is hidden, so they are at their places and have no number. `left`, `right`
        (issue #130): one gold end is hidden. A full bar without its left end has a number, at another place; without its right end it has none."""
        out, n = drag.raw_frame(frame(bars=None, art=200 if new else 45)).copy(), 20 * (2 * pair + new)
        if front != 'bar':
            out[438:458, 48:456] = base.cv2.imread(str(HERE / 'golden' / 'bars-old-new.png'))[n:n + 20]
        if front == 'number':
            self.no_number(out)
        if front in ('left', 'right'):
            x = bar_ends.read(out)[0][0] - 14 if front == 'left' else bar_ends.read(out)[-1][1] - 8
            out[438:460, x:x + 22] = (205, 190, 255)
        return raw(out)

    def no_number(self, out):
        """OUT with a sign in front of the last part of each HP bar."""
        for _, x1, *_ in bar_ends.read(out):
            out[438:460, x1 - 14:x1 + 2] = (205, 190, 255)
        return out

    def auto_after(self, first, *then, pair):
        """The answer of auto-wave: a preview plan on the old enemy with a rule, the tap on Auto, the picture FIRST (no HP bar of it can be read, so the service asks for three more), and then the pictures THEN."""
        self.app.start()
        self.app.rules(RULE)
        self.app.plan(self.enemy(pair=pair))
        self.app.post('session/wave', dict(step='same', mode='auto-wave', icon_read='unknown'))
        self.assertEqual(self.app.plan(self.enemy(pair=pair, **first))['need']['code'], 'bar_hidden')
        return self.app.plan(*(self.enemy(pair=pair, **picture) for picture in then))

    def test_a_sign_in_front_of_the_bar_does_not_hide_a_new_enemy(self):
        """2026-12-27: auto-wave gave a path and a GO with the rule of the old enemy on a NEW one. Pair 0: something hides the whole bar of the old enemy on the first picture. Pair 1 (review): a sign hides the last
        part of the bar of the new one there. That picture took the place of the old enemy, so the clear pictures after it were compared with nothing, or with the new enemy himself."""
        clear = dict(new=True)
        for pair, first in enumerate((dict(front='bar'), dict(new=True, front='number'))):
            with self.subTest((pair, 'preview')):   # the path comes in each case, and at the clear picture the rules are to check. The first picture after the rules has no bar: it is no enemy to compare with
                self.app.start()
                self.app.rules(RULE)
                self.assertEqual([self.app.plan(self.enemy(pair=pair, **picture))['rules_now']['open'] for picture in (dict(front='bar'), {}, first, clear)], [False, False, False, True])
            for then in ((clear, clear, clear), (first, clear, clear)):
                with self.subTest((pair, 'auto-wave', then)):
                    answer = self.auto_after(first, *then, pair=pair)
                    self.assertNotIn('plan', answer)
                    self.assertEqual((answer['refused']['code'], answer['auto']['may_continue'], answer['rules_now'], self.session.plan), ('rules_check', False, dict(line='total 5+', open=True), None), answer)

    def test_the_picture_that_is_planned_is_compared(self):
        """Issue #130, the first form of the look: a sign hides one end of the bar of the OLD enemy on the first picture, and a new enemy stands on the next ones. The first picture was compared, another one was
        planned, and auto-wave gave a GO with the rule of the old enemy. The same with the sign in front of the new enemy, on the first picture and once more on the second one."""
        clear, old, new = dict(new=True), ('left', 'right'), (('left',), ('left', 'right'))   # (pair 0: without its right end the last bar of the new enemy is gone, and nothing has to be asked)
        for pair in (0, 1):
            for first in (*(dict(front=front) for front in old), *(dict(new=True, front=front) for front in new[pair])):
                for then in ((clear, clear, clear), (first, clear, clear)):
                    with self.subTest((pair, then)):
                        answer = self.auto_after(first, *then, pair=pair)
                        self.assertEqual(('plan' in answer, answer.get('refused', {}).get('code'), answer['rules_now']['open'], self.session.plan), (False, 'rules_check', True, None), answer)

    def test_the_picture_that_is_not_clear_is_compared_too(self):
        """No question of before gets lost: the next picture is compared with the enemy of the wave AND with the picture that was not clear."""
        self.app.start()
        self.app.rules(RULE)
        self.assertEqual([self.app.plan(self.enemy(**picture))['rules_now']['open'] for picture in ({}, dict(new=True, front='number'), {})], [False, False, True])

    def test_a_sign_in_front_of_the_next_bar(self):
        """Issue #138, L2, behind a sign (gods-night/b m55): the bar was at 60 percent, a sign stands in front of the next one, and then it is clear and full: an HP bar ended."""
        self.app.start()
        self.app.rules(RULE)
        self.assertEqual([self.app.plan(picture)['rules_now']['open'] for picture in (shot(60), raw(self.no_number(filled(100).copy())), shot(100))], [False, False, True])

    def test_a_sign_in_front_of_the_bar_of_the_same_enemy(self):
        """The same signs in front of the enemy of the wave: auto-wave goes on, as before."""
        for pair, first in ((0, dict(front='bar')), (1, dict(front='number')), (1, dict(front='left'))):   # (without its right end the rules are to check for nothing, as before issue #130: a bar at another place)
            for then in (({}, {}, {}), (first, {}, {})):
                with self.subTest((pair, then)):
                    answer = self.auto_after(first, *then, pair=pair)
                    self.assertEqual(('plan' in answer, answer['auto']['may_continue'], answer['rules_now']['open']), (True, True, False), answer)
                    self.assertTrue(self.app.confirm(answer['plan'], lambda: self.enemy(pair=pair))['go'])   # noqa: B023


class CarriedOff(Carried):
    SWITCH = Started.OFF


class AnotherBattle(Moves):
    """Work order 162 round 2 (review 159, M1): the first enemy of ANOTHER battle, and nobody tapped Next wave, because the service did not see the battle before end. With Enemy read ON the question about the
    icon holds auto-wave there, and a rule about the enemy has `rules_check`. With OFF nothing held a wave without such a rule: one tap on Auto played. Now auto-wave asks ONE question, and the next tap on
    Auto is the answer."""
    LINES = (('plain', {}), ('total most', {'--total-combos': 'max'}), ('a rule about the path', {'--move-time-ms': '4000'}), ('a rule about the enemy', RULE))
    PHONE = 'Another enemy? New battle or wave: tap Next wave. The same enemy: tap Auto again.'

    def new(self, percent=100, **look):
        """The first enemy of the next battle: his bar has the place of the one before, and his picture is another one."""
        return shot(percent, other(), **{'art': 200, **look})

    def begin(self, off=True, flags=None, mode='preview'):
        type(self).screen = {}
        self.app.start(mode=mode, flags=flags or {}, **self.switch(off))

    @staticmethod
    def switch(off):
        return dict(enemy_read=False) if off else {}

    def quick(self, *pictures, **body):
        """The code of the answer to a planning frame whose search is left out: `no_plan` when nothing held it before the search."""
        with patch.object(self.bridge.seam, 'plan', side_effect=turn.Stop('no_plan: a stand-in for the search')):
            answer = self.app.plan(*pictures, **body)
        return answer['refused']['code'] if 'refused' in answer else answer['need']['code']

    def tap(self, **more):
        """The tap on Auto (after `Still wave N?` also the Yes): the wave step `same`."""
        return self.app.post('session/wave', dict(step='same', mode='auto-wave', **more))

    # ---- the six ways of the review: each one ends in front of the first enemy of the next battle, before the last tap on Auto

    def saw_the_end(self, off, flags):
        plan = self.moved('auto-wave', flags, **self.switch(off))
        type(self).screen = dict(victory=True)
        self.after(plan, dark(), 7)
        self.assertTrue(self.after(plan, dark(2))['battle_over'])
        type(self).screen = {}
        return plan

    def lost_the_end(self, off, flags):
        plan = self.saw_the_end(off, flags)   # and that answer did not arrive: Auto, Yes, and once more
        self.assertEqual(self.app.result(plan, dark(3))['refused']['code'], 'plan_gone')
        self.tap()

    def next_wave(self, off, flags):
        self.saw_the_end(off, flags)
        self.assertEqual(self.app.post('session/wave', dict(step='next', mode='preview'))['wave'], 2)

    def not_sure(self, off, flags):
        plan = self.moved('auto-wave', flags, **self.switch(off))
        self.after(plan, frame(other(), bars=None))
        self.open(self.after(plan, frame(other(), bars=None), 31))   # `Still wave 1?`

    def own_hand(self, off, flags):
        plan = self.moved('auto-wave', flags, **self.switch(off))
        self.after(plan, shot(60, other()))
        answer = self.after(plan, shot(60, other()))   # the last move of the app is judged whole; the rest of the battle he plays himself
        self.assertEqual((answer['wave'], answer['sub_wave']), ('same', 'same'), answer)

    def another_stage(self, off, flags):
        self.begin(off, flags)
        self.assertEqual(self.quick(shot(100)), 'no_plan')   # a plan in the first stage, no move, and he leaves it

    def test_the_six_ways_into_another_battle(self):
        held = dict.fromkeys(('saw_the_end', 'lost_the_end'), 'battle_over')
        for way in ('saw_the_end', 'lost_the_end', 'next_wave', 'not_sure', 'own_hand', 'another_stage'):
            for off in (False, True):
                for name, flags in self.LINES:
                    with self.subTest((way, 'OFF' if off else 'ON', name)):
                        getattr(self, way)(off, flags)
                        wave, line = self.session.wave, options.line(self.session.flags)
                        self.assertEqual((wave, line), (2, 'plain') if way == 'next_wave' else (1, options.line(flags)))
                        self.tap()
                        answer = self.app.plan(self.new())
                        enemy_rule = flags == RULE and way != 'next_wave'
                        want = held.get(way) or ('rules_check' if enemy_rule else 'enemy_rule' if not off else 'plan' if way == 'next_wave' else 'another_enemy')
                        self.assertEqual((answer.get('refused') or {}).get('code', 'plan'), want, answer)
                        if want != 'plan':
                            self.assertEqual((answer['auto']['may_continue'], self.session.plan, 'search' in answer), (False, None, False), answer)
                        if want == 'another_enemy':
                            self.assertEqual((answer['refused']['phone'], answer['refused']['again'], answer['refused']['cells'], answer['auto']['code'], answer['auto']['phone']), (self.PHONE, 'look', [], 'another_enemy', self.PHONE), answer)
                            self.assertEqual(self.tap(flags=flags)['flags'], flags)   # the next tap on Auto is the answer: `the same enemy`, with the rules of the wave
                            answer, want = self.app.plan(self.new()), 'plan'
                        if want == 'plan':
                            self.assertIn('plan', answer, answer)
                            self.assertEqual((answer['auto']['may_continue'], answer['wave'], answer['rules_now'], answer['warnings']), (True, wave, dict(line=line, open=False), []), answer)
                            self.assertTrue(self.app.confirm(answer['plan'], self.new)['go'])

    def test_only_a_step_that_names_the_rules_is_the_answer(self):
        """The answer of the service with the question can be lost: then nobody has read it, and the app makes the step of an ordinary tap on Auto. The question comes again, as often as it takes."""
        self.another_stage(True, {})
        for _ in range(3):
            self.tap()
            self.assertEqual(self.quick(self.new()), 'another_enemy')
        self.assertEqual(self.quick(self.new()), 'auto_stopped')   # and without a step nothing opens, as after every stop
        self.app.post('session/wave', dict(step='same', mode='preview'))   # Plan in between: a path in preview, and no answer
        self.assertEqual(self.quick(self.new()), 'no_plan')
        self.tap()
        self.assertEqual(self.quick(self.new()), 'another_enemy')
        self.tap(flags={})
        self.assertEqual(self.quick(self.new(60)), 'no_plan')
        self.tap()   # one question: from now on this is the enemy of the wave
        self.assertEqual(self.quick(self.new()), 'no_plan')

    def test_next_wave_and_a_new_strategy_are_answers_too(self):
        self.another_stage(True, {'--total-combos': 'max'})
        self.tap()
        self.assertEqual(self.quick(self.new()), 'another_enemy')
        self.assertEqual(self.app.post('session/wave', dict(step='next', mode='preview'))['rules_now']['line'], 'plain')
        self.tap()
        self.assertEqual(self.quick(self.new()), 'no_plan')
        self.another_stage(True, {})
        self.tap()
        self.assertEqual(self.quick(self.new()), 'another_enemy')
        self.assertEqual(self.app.rules({'--total-combos': 'max'})['flags'], {'--total-combos': 'max'})   # Strategy, Use: he said the strategy for the enemy that stands there
        self.tap()
        self.assertEqual(self.quick(self.new()), 'no_plan')

    def test_nothing_is_asked_in_preview_and_no_plan_and_no_go_there_takes_the_question_away(self):
        self.another_stage(True, {})
        plan = self.go(self.new(), self.new())   # the path is there, he looks at it and taps Go
        answer = self.judged(plan, shot(70, other(2), art=200))
        self.assertEqual((answer['wave'], answer['sub_wave'], answer['board_changed']), ('same', 'same', True), answer)
        self.assertEqual(self.app.plan(frame=answer['frame_ids'][-1])['warnings'], [])   # the next path, and no word about the enemy
        self.tap()
        self.assertEqual(self.quick(self.new(100)), 'another_enemy')
        self.begin()   # the same moves in the first battle: no question
        plan = self.go(shot(80), shot(80))
        self.judged(plan, shot(60, other()))
        self.tap()
        self.assertEqual(self.quick(shot(60, other())), 'no_plan')

    def test_a_picture_that_is_not_clear_is_never_the_enemy_of_the_wave(self):
        """Review 159 round 2, R2-L2: a plan in preview while an effect covers a part of the new enemy (a picture between the limits). Nothing is asked there, and the clear picture is still compared with the enemy
        of the battle before, not with this one."""
        def moved(rows):
            out = filled(70).copy()
            out[150:150 + 21 * rows] = 230   # ROWS of the 14 rows of the enemy picture are other ones (4: a share of 0.29, 8: 0.57)
            return raw(out, other())
        self.another_stage(True, {})
        self.assertEqual(self.quick(moved(4)), 'no_plan')
        self.tap()
        self.assertEqual(self.quick(moved(8)), 'another_enemy')

    def test_the_next_stage_of_the_same_chapter(self):
        """R2-L1: the same scene, small enemies at other places."""
        self.another_stage(True, {})
        self.tap()
        self.assertEqual(self.quick(frame(other(), bars='alone_pair')), 'another_enemy')

    def test_the_answer_is_about_the_enemy_of_the_question(self):
        """He reads the question, plays that battle by hand too, and taps Auto in a third one."""
        self.another_stage(True, {})
        self.tap()
        self.assertEqual(self.quick(self.new()), 'another_enemy')
        self.tap(flags={})
        self.assertEqual(self.quick(self.new(art=120)), 'another_enemy')
        self.tap(flags={})
        self.assertEqual(self.quick(self.new(art=120)), 'no_plan')

    def test_he_has_hit_the_new_enemy_by_hand_before_the_tap_on_auto(self):
        """Both battles have one wave, so both show 0 coins (as the battles of the owner of 2026-12-26). The bar of the new enemy is not full any more: the rule of the tools says `unsure`, and the picture says it."""
        for look in ({}, dict(count=(0, 0))):
            self.begin()
            self.assertEqual(self.quick(shot(100, **look)), 'no_plan')
            self.tap()
            self.assertEqual(self.quick(self.new(70, **look)), 'another_enemy')

    def test_a_bar_that_is_hidden_on_the_first_picture(self):
        """An effect in front of the bar: the service asks for more pictures, and the one that is planned is the one that counts."""
        self.another_stage(True, {})
        self.tap()
        hidden = lambda: frame(other(), bars=None, art=200)   # noqa: E731
        self.assertEqual(self.quick(hidden()), 'bar_hidden')
        self.assertEqual(self.quick(hidden(), self.new(), self.new()), 'another_enemy')
        self.assertEqual(self.app.post('session/wave', dict(step='next', mode='auto-wave'))['wave'], 2)
        self.assertEqual(self.quick(hidden()), 'bar_hidden')
        self.assertEqual(self.quick(hidden(), self.new(), self.new()), 'no_plan')

    def test_the_picture_that_is_planned_is_the_enemy_of_the_wave(self):
        """Issue #152, REL2-L3: in preview the service plans on the second picture when a rune is not clear under the green grid on the first one. It kept the first one as the enemy of the wave, so the judged picture
        after that move did not take its place."""
        self.begin()
        first = shot(80)
        fault = lambda _bridge, picture, _flags: ('grid_doubt', 'made up') if np.array_equal(picture, drag.raw_frame(first)) else None   # noqa: E731
        with patch.object(core.Bridge, '_grid_fault', fault):
            answer = self.app.plan(first, shot(80))
        self.assertIs(self.session.met, self.session.plan['frame'])
        self.assertFalse(np.array_equal(self.session.met, drag.raw_frame(first)))
        self.app.confirm(answer['plan'], lambda: shot(80))
        self.judged(answer['plan'], shot(60, other()))
        self.assertIs(self.session.met, self.session.last)

    def test_the_arena_has_its_own_question(self):
        for flags in ({}, {'--total-combos': 'max'}):
            self.another_stage(True, flags)
            self.tap()
            self.assertEqual(self.app.plan(self.new(arena=True))['refused']['code'], 'read_defender')


class Texts(unittest.TestCase):
    def test_the_short_texts(self):
        self.assertEqual((core.phone_text('another_enemy'), len(AnotherBattle.PHONE) <= 90), (AnotherBattle.PHONE, True))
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


# Issue #196: keep each class in one shard so Moves.setUpClass runs once per class.
SHARD_GROUPS = [
    ['Carried', 'TheOtherCalls'],
    ['CarriedOff', 'TheOtherCallsOff'],
    ['AnotherBattle', 'NoWord', 'NoWordOff'],
    ['TheEnd', 'TheEndOff', 'Texts'],
]


if __name__ == '__main__':
    unittest.main()
