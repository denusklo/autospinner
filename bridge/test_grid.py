"""Work order 164 (issue #145): a board under the green grid 結界地型 through the HTTP interface of the bridge: the real planner, the real gate, the real first live rule. No recordings, no device, no adb.
The boards are fixtures of the tools with the measured picture of the grid laid over them (grid_board.lay); the recorded boards are in the tour skill, test_wo164_replay.py.

  Preview    a grid board plans, says its line, and another picture of the pulse gets the GO. Work order 174: the kind `grid` has its live proof, so auto-wave plays the board, with L shapes too
  Live       a live picture of another board, without the grid, with a new mark or with two runes that changed places gets none
  Look       work order 166: the user said that the grid is there and a picture does not show it: one more look before the plan, one more live picture before the plan is closed
  Doubt      review 166, M1: under the grid the reader flags a rune that is a saved plain one: one more look, one more live picture, and never a path or a GO with the flag
  Glowing    work order 166: an enhanced rune with a Pandora skull, which the reader flags (`Heart+`): a path and a GO, with and without the grid
  Marked     a real mark under the grid stops the plan
  Recorded   the owner's two boards of 2026-12-26, the board of 2026-12-16 and one of 2026-12-01 as they were recorded: a path, and a GO for another picture of the same board (they skip without the
             recordings)
  FirstBatch only the first batch counts: no combo rule, `most`, a floor of the whole move, a mechanic target; and the wave rule --overlay=grid without a grid on the picture
  Limit      work order 166: every search of one plan call ends before one time, in both passes together
"""
import os
from pathlib import Path
import re
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_bridge as tb  # noqa: E402  (the service, the app and the frames of the bridge tests)
import cv2  # noqa: E402
import numpy as np  # noqa: E402
import core  # noqa: E402
import phone_texts  # noqa: E402
import seam  # noqa: E402
import spin_one  # noqa: E402
import make_wo164_grid as made  # noqa: E402
import make_wo166_fixtures as made166  # noqa: E402
import turn  # noqa: E402

grid = spin_one.grid_board
RECORDINGS = made.SHOTS is not None and all((made.SHOTS / name).is_file() for _, _, names in made.FRAMES.values() for name in names)
MODEL = Path(os.environ.get('TOS_CELLS_DATA') or tb.seam.ROOT / 'phone/datasets/cells')
FIX = tb.FIX
KINDS = seam.ROOT / 'phone' / 'tools' / 'fixtures' / 'state-kinds'
FIRST, UNSEEN = 'Grid: only the first batch clears.', 'The PC sees no green grid on this board.'
LETTERS = turn.PLAIN


def picture(phase=0.1, board=None):
    """The bytes of a capture: BOARD (the plain board of the tools) under the grid at PHASE of its pulse; None: without the grid."""
    shown = seam.decode(tb.frame(tb.PLAIN if board is None else board))[1]
    shown = shown if phase is None else grid.lay(shown, phase)
    return cv2.cvtColor(shown, cv2.COLOR_BGR2RGB).tobytes()


def put(board, x, y, crop):
    out = board.copy()
    out[90 * y:90 * y + 90, 90 * x:90 * x + 90] = cv2.resize(crop, (90, 90), interpolation=cv2.INTER_AREA)
    return out


def of_board(name, x, y):
    return cv2.imread(str(FIX / name))[90 * y:90 * y + 90, 90 * x:90 * x + 90]


class Grid(tb.Http):
    QUICK = {'--total-combos': '3+'}   # one search: without a floor of the user the tools climb to the most combos of the first batch, five to eight searches (class FirstBatch)

    def planned(self, phase=0.1, flags=None, board=None, mode='preview'):
        self.app.start(mode=mode, flags=self.QUICK if flags is None else flags)
        return self.app.plan(picture(phase, board))

    def log(self):
        return (self.session.folder / 'actions.log').read_text(encoding='utf-8')

    def auto_text(self, answer, name, icon):
        """ANSWER, a refused live picture in auto-wave, says that auto has stopped and names the key Auto, and the tap on it is true: the wave step and the next plan go on."""
        said = phone_texts.LATER[name]
        self.assertEqual((answer['refused']['phone'], answer['auto']['phone']), (said, said), answer)
        self.assertRegex(said, r'Auto has stopped: tap Auto to go on\.$')
        self.assertNotIn('Go again', said)
        step = self.app.post('session/wave', dict(step='same', mode='auto-wave', icon_read=icon))
        self.assertEqual((step['auto']['may_continue'], step['rules_now']['open']), (True, False), step)
        plan = self.app.plan(picture(0.45))
        self.assertEqual(plan.get('auto'), dict(may_continue=True, reason=None), plan)


class Preview(Grid):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.service.bridge.speeds['states'] = (('--search-ms=0', '--search-states=200000'), None)   # (issue #155, L9)

    def test_a_path_its_line_and_a_go_for_another_picture_of_the_pulse(self):
        plan = self.planned(0.1)
        self.assertIn('plan', plan, plan)
        self.assertEqual(''.join(plan['board']), LETTERS)
        self.assertNotIn('first_live_kind', plan)
        self.assertEqual(plan['warnings'][0], FIRST)
        self.assertNotIn(UNSEEN, plan['warnings'])
        log = self.log()
        self.assertIn('| ' + FIRST, log)
        self.assertRegex(log, r'\| GRID 結界地型: taken out of the picture \(phase 0\.1\d, it explains (?:99|100)% of the wood between the runes\); all 30 cells read by hue and symbol as the plan has them')
        answer = self.app.confirm(plan['plan'], lambda: picture(0.95))
        self.assertTrue(answer.get('go'), answer)
        self.assertFalse(answer['same_pixels'])
        self.assertEqual(answer['path'], plan['path'])

    def test_auto_wave_plays_it(self):
        """Work order 174 (first_live.PROVEN): alone, and with the rule for L shapes as in the ten moves of the proof. Without the word about the icon, for a live picture with two runes that changed places and for
        one without the grid auto stops as before (with the word of the user that the grid is there, the last one leaves the plan open for ONE more live picture: work order 166)."""
        icon = tb.defender.read(seam.decode(picture())[1]).label
        moved = put(put(tb.PLAIN, 1, 1, tb.PLAIN[90:180, 180:270]), 2, 1, tb.PLAIN[90:180, 90:180])
        for flags, speed in ((self.QUICK, 'full'), ({'--l-groups': '1', '--overlay': 'grid'}, 'states')):
            for name, live, again in (('the same board', picture(0.3), None), ('two runes changed places', picture(0.8, moved), 'new_plan'), ('no grid', picture(None), 'fresh_frame' if '--overlay' in flags else 'new_plan')):
                with self.subTest(name, flags=flags):
                    self.app.start(mode='auto-wave', flags=flags, speed=speed)
                    if not again:
                        self.assertEqual(self.app.plan(picture(0.2))['refused']['code'], 'enemy_rule')
                    self.app.post('session/wave', dict(step='same', mode='auto-wave', icon_read=icon))
                    plan = self.app.plan(picture(0.2))
                    self.assertIn('plan', plan, plan)
                    self.assertEqual(('first_live_kind' in plan, plan['auto'], FIRST in plan['warnings']), (False, dict(may_continue=True, reason=None), True), plan)
                    answer = self.app.confirm(plan['plan'], lambda: live)   # noqa: B023  (called at once)
                    self.assertEqual((answer['go'], (answer.get('refused') or {}).get('again')), (again is None, again), answer)
                    self.assertEqual('GO given to the app' in self.log(), again is None)
                    if again:
                        self.assertEqual((answer['refused']['code'], answer['auto']['may_continue']), ('board_changed', False), answer)
                    if again == 'fresh_frame':
                        self.auto_text(answer, 'grid_go_auto', icon)


class Live(Grid):
    def test_a_live_picture_that_is_not_the_board_of_the_plan(self):
        shield, small = cv2.imread(str(KINDS / 'blessed-w4b-12.png')), tb.PLAIN[180:270, 270:360].copy()
        small[20:50, 20:50] = 255
        moved = tb.PLAIN.copy()
        moved[90:180, 90:180], moved[90:180, 180:270] = tb.PLAIN[90:180, 180:270], tb.PLAIN[90:180, 90:180]   # two neighbours changed places
        self.assertNotEqual(LETTERS[7], LETTERS[8])
        for name, live, said in (('two runes changed places', picture(0.8, moved), r'refused \[\(1, 1\), \(2, 1\)\]|1,1 2,1'), ('the grid is gone', picture(None), 'Board comparison refused|the green grid is not on this picture'),
                                 ('another board', picture(0.8, tb.other_board()), 'Board comparison refused'), ('a new mark', picture(0.8, put(tb.PLAIN, 3, 2, shield)), r'3, ?2'),
                                 ('a small new mark, below the limit of the comparison of drag.py', picture(0.3, put(tb.PLAIN, 3, 2, small)), r'grid board changed after planning: .* in the cells 3,2')):
            with self.subTest(name):
                plan = self.planned(0.1)
                answer = self.app.confirm(plan['plan'], lambda: live)
                self.assertEqual((answer['go'], answer['refused']['code']), (False, 'board_changed'), answer)
                self.assertRegex(answer['refused']['text'], said)

    def test_a_plan_without_the_grid_and_a_live_picture_with_it(self):
        plan = self.planned(None)
        self.assertNotIn('first_live_kind', plan)
        self.assertNotIn(FIRST, plan['warnings'])
        answer = self.app.confirm(plan['plan'], lambda: picture(0.8))
        self.assertEqual((answer['go'], answer['refused']['code']), (False, 'board_changed'), answer)


class Look(Grid):
    RULE = {'--overlay': 'grid', **Grid.QUICK}

    def test_a_planning_picture_without_the_grid_asks_for_another_look(self):
        for name, first in (('no grid', None), ('a grid that fades in', -1.15)):
            with self.subTest(name):
                need = self.planned(first, flags=self.RULE)
                self.assertEqual({k: need['need'][k] for k in ('frames', 'gap_ms', 'code', 'phone')}, dict(frames=2, gap_ms=400, code='grid_hidden', phone='The picture does not show the green grid. Looking again.'), need)
                self.assertNotIn('refused', need)
                self.assertFalse(list(self.session.folder.glob('t*.log')))   # nothing was searched on it
                self.assertRegex(self.log(), r'bridge \| plan looks again: grid_hidden: ')
                plan = self.app.plan(tb.again(picture(first), 2), picture(0.4))   # the first of them is hidden too: the second one is the planning picture
                self.assertEqual(''.join(plan['board']), LETTERS, plan)
                self.assertIn(FIRST, plan['warnings'])
                self.assertNotIn(UNSEEN, plan['warnings'])
                self.assertTrue(self.app.confirm(plan['plan'], lambda: picture(1.7))['go'])
                self.assertEqual(self.app.plan(picture(first), exclude=None).get('need', {}).get('code'), None if self.session.move else 'grid_hidden')

    def test_it_asks_once_and_then_the_tools_judge_the_picture(self):
        self.assertIn('need', self.planned(None, flags=self.RULE))
        plan = self.app.plan(tb.again(picture(None), 2), tb.again(picture(None), 3))
        self.assertEqual(plan['warnings'][:2], [FIRST, UNSEEN], plan)   # as before this order: an ordinary board, planned by the stricter rule
        self.assertIn('need', self.app.plan(tb.again(picture(None), 4)))   # the next plan looks again
        self.assertEqual(self.app.plan(tb.again(picture(None), 5))['warnings'][:2], [FIRST, UNSEEN])   # one picture in the place of two: no second question

    def test_it_never_asks_where_the_app_cannot_answer(self):
        self.app.start(flags=self.RULE)
        self.app.plan(picture(None))
        plan = self.app.plan(tb.again(picture(None), 2), tb.again(picture(None), 3))
        other = self.app.plan(frame=plan['frame_ids'][0], exclude=[plan['plan']])   # another plan for the same picture: the app takes no `need` there
        self.assertNotIn('need', other)
        go = cv2.imread(str(FIX / 'marks' / 'w5-board.png'))   # a GO tag: the tools ask for their own five pictures
        self.app.start(flags=self.RULE)
        self.assertNotEqual((self.app.plan(picture(None, go)).get('need') or {}).get('code'), 'grid_hidden')
        for flags in ({}, {'--first-combos': '3+'}):   # without the word of the user the tools look for the grid by themselves
            self.assertIn('plan', self.planned(None, flags=flags))

    def test_a_live_picture_without_the_grid_leaves_the_plan_open_once(self):
        plan = self.planned(0.1, flags=self.RULE)
        answer = self.app.confirm(plan['plan'], lambda: picture(None))
        self.assertEqual((answer['go'], answer['refused']['again'], answer['refused']['phone']), (False, 'fresh_frame', 'The picture did not show the green grid. Tap Go again.'), answer)
        self.assertEqual({k: answer['again'][k] for k in ('code', 'after_ms')}, dict(code='grid_hidden', after_ms=400))
        self.assertFalse(answer['rules_now']['open'])
        self.assertTrue(self.app.confirm(plan['plan'], lambda: picture(1.8))['go'])   # judged from zero
        plan = self.planned(0.1, flags=self.RULE)
        self.app.confirm(plan['plan'], lambda: picture(None))
        answer = self.app.confirm(plan['plan'], lambda: tb.again(picture(None), 7))
        self.assertEqual((answer['refused']['code'], answer['refused']['again'], 'again' in answer), ('board_changed', 'new_plan', False), answer)
        self.assertEqual(self.app.confirm(plan['plan'], lambda: picture(0.3))['refused']['code'], 'plan_gone')

    def test_after_one_tap_with_no_go_such_a_live_picture_waits_for_his_go(self):
        """The switch "no Go" of the app (`nobody_looks`): the answer has the wish of auto-wave. The app follows it in neither of the two (`LOOKS` in Turns.kt), so the path waits, and the words name his Go. It says nothing
        about the enemy."""
        self.app.start(flags=self.RULE, enemy_read=False)
        plan = self.app.plan(picture(0.1), nobody_looks=True)
        self.assertNotIn('unread', plan)
        answer = self.app.confirm(plan['plan'], lambda: picture(None), nobody_looks=True)
        self.assertEqual((answer['go'], answer['refused']['again'], answer['refused']['phone'], answer['again']['code'], answer['rules_now']['open']),
                         (False, 'fresh_frame', phone_texts.LATER['grid_go'], 'grid_hidden', False), answer)
        self.assertTrue(self.app.confirm(plan['plan'], lambda: picture(1.8))['go'])

    def test_a_live_picture_with_another_board_closes_the_plan_at_once(self):
        plan = self.planned(0.1, flags=self.RULE)
        other = cv2.imread(str(FIX / 'turn-native.png'))[:450]   # (a real board: the rows of tb.other_board lie on the wood of other places, and no grid is seen there)
        answer = self.app.confirm(plan['plan'], lambda: picture(0.8, other))
        self.assertEqual((answer['refused']['code'], answer['refused']['again']), ('board_changed', 'new_plan'), answer)
        plan = self.planned(0.1)   # the grid was seen, and the user did not say it: as before this order
        answer = self.app.confirm(plan['plan'], lambda: picture(None))
        self.assertEqual((answer['refused']['code'], answer['refused']['again']), ('board_changed', 'new_plan'), answer)
        self.planned(None, flags=self.RULE)   # the user said it, and no picture showed it: the plan was not made under the grid, so a live picture without the grid is nothing special
        plan = self.app.plan(tb.again(picture(None), 2), tb.again(picture(None), 3))
        answer = self.app.confirm(plan['plan'], lambda: picture(None, tb.other_board()))
        self.assertEqual((answer['refused']['code'], answer['refused']['again'], 'again' in answer), ('board_changed', 'new_plan', False), answer)

    def test_auto_wave_keeps_the_order_of_its_pictures(self):
        """Its first picture is the one that shows every enemy HP bar (core.Bridge._before_plan), so a later one that shows the grid does not go in front of it."""
        shots = [SimpleNamespace(frame=seam.decode(picture(phase))[1]) for phase in (None, 0.4)]
        for mode, first in (('preview', 1), ('auto-wave', 0)):
            got, fault = self.bridge._grid_first(SimpleNamespace(mode=mode), shots, self.RULE)
            self.assertIs(got[0], shots[first], mode)
            self.assertEqual(fault and fault[0], 'grid_hidden' if mode == 'auto-wave' else None)


class Doubt(Grid):
    """Review 166, M1: on one of the 36 pictures of the battle the cell reader flagged a plain Light rune (`Light$`, a number 0.0003 above its limit), and the plan and the Go were refused. Here the green of a
    plain Light rune is 5 percent lower: it still is the saved rune, and the reader flags it."""
    AT = (4, 1)

    def tinted(self):
        board = tb.PLAIN.copy()
        x, y = self.AT
        self.assertEqual(LETTERS[6 * y + x], 'l')
        cell = board[90 * y:90 * y + 90, 90 * x:90 * x + 90]
        cell[..., 1] = (cell[..., 1] * 0.95).astype(np.uint8)
        return board

    def test_a_plan_asks_for_another_picture_and_takes_the_better_one(self):
        need = self.planned(0.4, board=self.tinted())
        self.assertEqual({k: need['need'][k] for k in ('frames', 'gap_ms', 'code', 'phone')}, dict(frames=2, gap_ms=400, code='grid_doubt', phone='A rune is not clear under the green grid. Looking again.'), need)
        self.assertIn('4,1:Light$', need['need']['why'])
        plan = self.app.plan(tb.again(picture(0.4, self.tinted()), 2), picture(1.2))   # the first of them has the fault too
        self.assertEqual((''.join(plan['board']), plan['warnings'][0]), (LETTERS, FIRST), plan)
        self.assertTrue(self.app.confirm(plan['plan'], lambda: picture(0.7))['go'])

    def test_the_flag_itself_is_never_overruled(self):
        self.assertIn('need', self.planned(0.4, board=self.tinted()))
        answer = self.app.plan(tb.again(picture(0.4, self.tinted()), 2), tb.again(picture(0.9, self.tinted()), 3))
        self.assertEqual((answer['refused']['code'], answer['refused']['cells']), ('unknown_rune', ['4,1']), answer)
        ice = cv2.imread(str(KINDS / 'iced-light.png'))   # a real mark on the same cell: refused at once, no other picture
        self.assertEqual(self.planned(0.4, board=put(tb.PLAIN, *self.AT, ice)).get('refused', {}).get('cells'), ['4,1'])
        self.assertIn('refused', self.planned(None, board=self.tinted()))   # without the grid: as before this order

    def test_auto_wave_says_what_to_tap_after_a_rune_that_is_not_clear(self):
        """Review 174, F1: the text of auto-wave for this reason (the one of the hidden grid: Preview.test_auto_wave_plays_it). An app that takes the other picture of the same plan by itself still gets the GO."""
        icon = tb.defender.read(seam.decode(picture())[1]).label
        for live in (None, picture(1.2)):
            self.app.start(mode='auto-wave', flags=self.QUICK)
            self.app.post('session/wave', dict(step='same', mode='auto-wave', icon_read=icon))
            plan = self.app.plan(picture(0.1))
            answer = self.app.confirm(plan['plan'], lambda: picture(0.9, self.tinted()))
            self.assertEqual((answer['go'], answer['refused']['again'], answer['again']['code']), (False, 'fresh_frame', 'grid_doubt'), answer)
            if live:
                self.assertTrue(self.app.confirm(plan['plan'], lambda: live)['go'])   # noqa: B023  (called at once)
            else:
                self.auto_text(answer, 'grid_doubt_auto', icon)

    def test_a_live_picture_leaves_the_plan_open_once(self):
        plan = self.planned(0.1)   # the user did not say that the grid is there: the picture shows it
        answer = self.app.confirm(plan['plan'], lambda: picture(0.9, self.tinted()))
        self.assertEqual((answer['go'], answer['refused']['again'], answer['refused']['phone'], answer['again']['code']), (False, 'fresh_frame', 'A rune was not clear under the green grid. Tap Go again.', 'grid_doubt'), answer)
        self.assertTrue(self.app.confirm(plan['plan'], lambda: picture(1.2))['go'])
        plan = self.planned(0.1)
        self.app.confirm(plan['plan'], lambda: picture(0.9, self.tinted()))
        answer = self.app.confirm(plan['plan'], lambda: picture(1.3, self.tinted()))
        self.assertEqual((answer['go'], answer['refused']['code'], 'again' in answer), (False, 'answer_missing', False), answer)
        self.assertEqual(self.app.confirm(plan['plan'], lambda: picture(0.3))['refused']['code'], 'plan_gone')
        plan = self.planned(0.1)
        both = put(self.tinted(), 2, 2, cv2.imread(str(KINDS / 'blessed-w4b-12.png')))   # and a real mark on another cell: the plan is closed at once
        answer = self.app.confirm(plan['plan'], lambda: picture(0.9, both))
        self.assertEqual((answer['go'], 'again' in answer), (False, False), answer)
        self.assertEqual(self.app.confirm(plan['plan'], lambda: picture(0.3))['refused']['code'], 'plan_gone')


class Glowing(Grid):
    """The crops are from the battle of 2026-12-26 (make_wo166_fixtures.py): at 0,0 an enhanced Heart with a skull, for which each plan ended with `ABORT=unknown-or-special 0,0:Heart+`."""
    def board(self, name, x, y):
        names = [row[0] for row in made166.SKULLS]
        strip = cv2.imread(str(FIX / 'wo166' / 'skull-runes.png'))
        return put(tb.PLAIN, x, y, strip[:, 90 * names.index(name):90 * names.index(name) + 90])

    def test_a_path_and_a_go(self):
        for name, letter, at in (('heart', 'h', (0, 0)), ('water', 'w', (0, 2)), ('fire', 'f', (0, 3)), ('wood', 'g', (4, 1))):
            for first, live in ((None, None), (0.1, 1.7)) if name == 'heart' else ((None, None),):
                with self.subTest(name, phase=first):
                    board = self.board(name, *at)
                    plan = self.planned(first, board=board)
                    self.assertIn('plan', plan, plan)
                    self.assertEqual(plan['board'][at[1]][at[0]], letter)
                    self.assertRegex(self.log(), rf'cell {at[0]},{at[1]} \w+: accepted by rule (?:e \(a Pandora skull on an enhanced rune|c \()')   # c: a PC with the labelled runes and the cell model knows the Wood
                    self.assertTrue(self.app.confirm(plan['plan'], lambda: picture(live, board) if first is not None else tb.again(picture(None, board)))['go'])

    def test_a_skull_rune_with_another_mark_gets_none(self):
        for name in ('glass shield', 'ice', 'weathered Light', 'lock glow'):
            with self.subTest(name):
                plan = self.planned(None, board=self.board(name, 0, 0))
                self.assertIn('refused', plan, plan)
                self.assertIn('0,0', plan['refused']['text'])


class Marked(Grid):
    def test_a_real_mark_under_the_grid_stops_the_plan(self):
        cases = {'glass shield': (cv2.imread(str(KINDS / 'blessed-w4b-12.png')), (5, 1)), 'full ice crystal': (cv2.imread(str(KINDS / 'frozen-full1.png')), (2, 2)),
                 'partly iced': (cv2.imread(str(KINDS / 'iced-light.png')), (0, 3)), 'no-entry sign': (of_board('wo127/slash-p2a-board.png', 0, 2), (3, 3)),
                 'shock': (of_board('wo127/shocked-a15b1w3-gate-board.png', 4, 4), (4, 0)), 'sticky glow': (of_board('wo127/sticky-relic-board.png', 2, 3), (1, 4))}
        for name, (crop, at) in cases.items():
            for phase in (0.0, 1.0):
                with self.subTest(name, phase=phase):
                    plan = self.planned(phase, board=put(tb.PLAIN, *at, crop))
                    self.assertIn('refused', plan, plan)
                    self.assertIn(f'{at[0]},{at[1]}', plan['refused']['text'])

    def test_a_board_of_another_kind_stops_by_name(self):
        plan = self.planned(0.5, board=cv2.imread(str(FIX / 'wo127' / 'slash-p2a-board.png')))
        self.assertRegex(plan['refused']['text'], 'grid_with_mark: .*no entry sign at .*No board with both was recorded')


def without_the_red_frame(shown):
    """The owner's second board as the app sends it: our app drew a red frame round 0,0 on the recorded native pictures, and it hides its windows for a capture. There the cell gets a saved Dark rune
    with a skull: the rune under the grid, the skull above it. Nothing else of the picture changes."""
    look = grid.look(shown)
    dead = next(cell for name, cell in turn.atlas()[-6:] if name == 'Dark')
    look.frame[620:710, 0:90] = dead
    out = shown.copy()
    out[620:710, 0:90] = np.where(turn.skull_mask()[..., None], dead, grid.lay(look.frame, look.phase)[620:710, 0:90])
    return out


@unittest.skipUnless(RECORDINGS, 'the recorded grid boards of the main folder are not here')
class Recorded(Grid):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.service.bridge.speeds['states'] = (('--search-ms=0', '--search-states=200000'), None)   # (issue #155, L9)

    def shot(self, name):
        frame = made.frame_of(name)
        return cv2.cvtColor(without_the_red_frame(frame) if 'look-20261226' in name else frame, cv2.COLOR_BGR2RGB).tobytes()

    def go_on(self, board, first, second, flags):
        letters, _, names = made.FRAMES.get(board) or made.UNSEEN[board]
        self.app.start(mode='preview', flags=flags, speed='states' if '--l-groups' in flags else 'full')
        plan = self.app.plan(self.shot(names[first]))
        self.assertIn('plan', plan, plan)
        self.assertEqual((' '.join(plan['board']), plan.get('first_live_kind')), (letters, None))
        self.assertIn(FIRST, plan['warnings'])
        live = self.shot(names[second])
        answer = self.app.confirm(plan['plan'], lambda: live if second != first else tb.again(live))
        self.assertTrue(answer.get('go'), answer)
        return plan

    def test_the_first_board_of_the_owner(self):
        for flags in ({}, {'--l-groups': '3'}, {'--l-groups': '3', '--overlay': 'grid'}):
            plan = self.go_on('first', 0, 0, flags)   # one picture of it was kept
        self.assertIn('3/3', str(plan['results']))

    @unittest.skipUnless((MODEL / 'models/ACTIVE').is_file() or (MODEL / 'model.npz').is_file(), 'no cell model (set TOS_CELLS_DATA): the board has three enhanced runes')
    def test_the_second_board_of_the_owner(self):
        self.go_on('owner2', 0, 1, {'--l-groups': '3'})
        self.go_on('owner2', 1, 2, {})

    @unittest.skipUnless((MODEL / 'models/ACTIVE').is_file() or (MODEL / 'model.npz').is_file(), 'no cell model (set TOS_CELLS_DATA): the board has an enhanced Light')
    def test_a_board_with_two_skulls_of_a_battle_that_the_measured_grid_never_saw(self):
        self.go_on('third', 0, 0, {'--total-combos': '6+'})   # the move of 2026-12-01 had this floor

    def test_the_board_of_2026_12_16(self):
        self.go_on('second', 0, 1, {})   # the darkest and the brightest picture of the pulse
        self.go_on('second', 1, 4, {'--l-groups': '2'})


class FirstBatch(Grid):
    QUICK = {}

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.service.bridge.speeds['states'] = (('--search-ms=0', '--search-states=200000'), None)   # (issue #155, L9: no time limit, so a pause of the machine ends no search)

    def test_the_most_first_batch_combos_without_a_combo_rule_and_with_most(self):
        whole = self.planned(None)   # the same board without the grid: the policy ranks the whole move
        for flags in ({}, {'--total-combos': 'max'}, {'--first-combos': 'max'}):
            plan = self.planned(0.4, flags=flags)
            self.assertIn('plan', plan, plan)
            self.assertGreaterEqual(plan['first_batch']['combos'], whole['first_batch']['combos'])
            self.assertRegex(self.log(), r'Grid: the most first-batch combos: the rules alone gave \d')
            self.assertFalse({r['rule'] for r in plan['rules']} & {'--total-combos', '--combo-policy'}, plan['rules'])
            # review 164, L4: the list has the floor of the search whose path is shown, not the last one that was asked, and says where it comes from
            floors = [(int(r['value'][:-1]), r['source']) for r in plan['rules'] if r['rule'] == '--first-combos']
            self.assertTrue(all(least <= plan['first_batch']['combos'] and source.startswith('the tools: ') for least, source in floors), (floors, plan['first_batch']))
            self.assertGreater(plan['search']['searches'], 1)

    def test_a_floor_of_the_whole_move_is_judged_by_the_first_batch(self):
        plan = self.planned(0.4, flags={'--total-combos': '4+'})
        self.assertGreaterEqual(plan['first_batch']['combos'], 4)
        self.assertIn('The floor of 4+ combos for the whole move is judged by the first batch', self.log())
        self.assertEqual([(r['value'], r['source']) for r in plan['rules'] if r['rule'] == '--first-combos'], [('4+', 'the user: the number for the whole move counts for the first batch')])
        plan = self.planned(0.4, flags={'--total-combos': '10+'})
        self.assertEqual(plan['refused']['code'], 'no_plan', plan)
        plan = self.planned(0.4, flags={'--total-combos': '8+', '--first-combos': '6'})
        self.assertIn('exactly 6 combos in it cannot meet the floor of 8', plan['refused']['text'])

    def test_runes_that_clear_in_twos(self):
        """Work order 168 (2消): only the first batch clears under the grid. A colour that clears in twos in every batch, or in the first one, counts by two there; `not 1st` never counts, and a line says so."""
        import plan_replay
        for value, two in (('w,h', 'wh'), ('w,h,first', 'wh'), ('w,h,later', '')):
            with self.subTest(value):
                plan = self.planned(0.4, flags={'--2-match': value, '--total-combos': '5+'})
                self.assertIn('plan', plan, plan)
                board = plan_replay.moved({(x, y): c for y, row in enumerate(plan['board']) for x, c in enumerate(row)}, [tuple(map(int, c.split(','))) for c in plan['path']])
                first = plan_replay.batches(board, two)[0]
                self.assertEqual((first.combos, sorted(f'{x},{y}' for x, y in first.cells)), (plan['first_batch']['combos'], sorted(plan['first_batch']['cells'])), plan)
                self.assertGreaterEqual(first.combos, 5)   # the floor of the whole move is a floor of the first batch here
                self.assertEqual(plan['first_live_kind'], {'w,h': 'two_match', 'w,h,first': 'two_match_first', 'w,h,later': 'two_match_later'}[value])   # (2消 has no live proof: it holds under the grid too)
                self.assertEqual((FIRST in plan['warnings'], spin_one.TWOS_LATER_LINE in plan['warnings']), (True, value == 'w,h,later'), plan['warnings'])
                self.assertEqual(spin_one.TWOS_LATER_LINE in self.log(), value == 'w,h,later')

    def test_runes_that_stay_on_the_board(self):
        """Work order 170 (`--keep`): only the first batch clears under the grid, so a kept colour has to stay out of that batch, and the solver is asked for that. All six: no rune can clear."""
        import plan_replay
        for flags, keep in (({'--keep': 'w,h'}, 'wh'), ({'--keep': 'f', '--first-wave-no': 'g'}, 'fg'), ({'--keep': 'f,first'}, 'f')):
            with self.subTest(flags):
                plan = self.planned(0.4, flags=flags)
                self.assertIn('plan', plan, plan)
                board = plan_replay.moved({(x, y): c for y, row in enumerate(plan['board']) for x, c in enumerate(row)}, [tuple(map(int, c.split(','))) for c in plan['path']])
                first = plan_replay.batches(board)[0]
                self.assertFalse(set(first.colours) & set(keep), plan)
                self.assertEqual((first.combos, FIRST in plan['warnings']), (plan['first_batch']['combos'], True))
                asked = [r for r in plan['rules'] if r['rule'] in ('--keep', '--first-wave-no')]
                self.assertEqual([(r['rule'], set(r['value'].split(',')), r['source']) for r in asked], [('--first-wave-no', set(keep), 'the user, this wave')])
        plan = self.planned(0.4, flags={'--keep': 'w,f,g,l,d,h'})
        self.assertEqual((plan['refused']['code'], plan['refused']['phone']), ('no_plan', 'No path: all six types are marked, so no rune can clear. Tap Rules.'), plan)

    def test_many_runes_of_a_colour(self):
        """Work order 170 (`--prefer`): under the grid the wish counts the first batch alone."""
        import plan_replay
        plan = self.planned(0.4, flags={'--clear-all': 'w,h,most'})
        self.assertIn('plan', plan, plan)
        board = plan_replay.moved({(x, y): c for y, row in enumerate(plan['board']) for x, c in enumerate(row)}, [tuple(map(int, c.split(','))) for c in plan['path']])
        first = sum(board[cell] in 'wh' for cell in plan_replay.batches(board)[0].cells)
        self.assertEqual(plan['preferred'], dict(types='wh', cleared=first, of=sum(c in 'wh' for c in board.values()), first_batch=first), plan)
        self.assertEqual([r['value'] for r in plan['rules'] if r['rule'] == '--prefer-when'], ['first'])

    def test_the_word_of_the_user_without_a_grid_on_the_picture(self):
        self.assertIn('need', self.planned(None, flags={'--overlay': 'grid'}))   # (class Look)
        plan = self.app.plan(tb.again(picture(None), 2), tb.again(picture(None), 3))
        self.assertIn('plan', plan, plan)
        self.assertEqual(plan['warnings'][:2], [FIRST, UNSEEN])
        self.assertNotIn('first_live_kind', plan)   # an ordinary board, planned by the stricter rule
        self.assertIn(UNSEEN, self.log())
        self.assertIn('Grid: the most first-batch combos: ', self.log())
        self.assertTrue(self.app.confirm(plan['plan'], lambda: picture(None))['go'])
        self.assertEqual(plan['rules_now'], dict(line='grid', open=False))
        seen = self.planned(0.4, flags={'--overlay': 'grid'})
        self.assertIn(FIRST, seen['warnings'])
        self.assertNotIn(UNSEEN, seen['warnings'])

    def test_a_mechanic_target_stays_as_it_is(self):
        """--l-groups is solved alone; with the grid, and with the word of the user, the search gets it unchanged."""
        for phase, flags in ((0.4, {'--l-groups': '1'}), (None, {'--l-groups': '1', '--overlay': 'grid'}), (0.4, {'--l-groups': '1', '--overlay': 'grid'})):
            self.app.start(flags=flags, speed='states')
            plan = self.app.plan(picture(phase))
            plan = self.app.plan(tb.again(picture(phase), 2), tb.again(picture(phase), 3)) if 'need' in plan else plan
            self.assertIn('plan', plan, plan)
            self.assertEqual([(r['rule'], r['value']) for r in plan['rules'] if r['rule'] not in ('--max-moves', '--search-ms', '--search-states')], [('--l-groups', '1')])
            self.assertIn(FIRST, plan['warnings'])


class Search(unittest.TestCase):
    """spin_one.first_batch_options and first_batch_search without a solver."""
    def test_the_options(self):
        got = spin_one.first_batch_options
        self.assertEqual(got(['--combo-policy=auto'])[:2], ([], 0))
        self.assertEqual(got(['--max-moves=24', '--total-combos=max'])[:2], (['--max-moves=24'], 0))
        self.assertEqual(got(['--total-combos=8+'])[:2], (['--first-combos=8+'], None))
        self.assertEqual(got(['--first-combos=6+', '--total-combos=8+'])[:2], (['--first-combos=8+'], None))
        self.assertEqual(got(['--first-combos=6+', '--total-combos=max'])[:2], ([], 6))
        self.assertEqual(got(['--first-combos=5'])[:2], (['--first-combos=5'], None))
        self.assertEqual(got(['--l-groups=3'])[:2], (['--l-groups=3'], None))
        for wrong in (['--first-combos=5', '--total-combos=8+'], ['--first-runes=20+', '--total-combos=6+']):
            with self.assertRaisesRegex(turn.Stop, '^grid_first_batch: '):
                got(wrong)
        self.assertEqual(spin_one.take_overlay(['--overlay=grid', '--dry']), (['--dry'], True))
        for wrong in (['--overlay=frost'], ['--overlay=grid', '--overlay=grid'], ['--overlay']):
            with self.assertRaises(ValueError):
                spin_one.take_overlay(wrong)

    def climb(self, reach, floor=0, until=26.0, step=0.0, late=()):
        """(the floors that the climb asks for, what its process says, its line) when the best path of the board has REACH first-batch combos: the rules alone give 2, a met floor gives exactly itself.
        Each search takes STEP seconds; a search of a floor in LATE is ended by the time."""
        asked, clock = [], tb.clocks.Hand(0.0)

        def solve(options, seconds):
            least = int(re.search(r'\d+', options[0])[0]) if options else 0
            asked.append((least, seconds))
            clock.forward(min(step, seconds))
            if least in late:
                raise tb.subprocess.TimeoutExpired('node', seconds)
            text = '\n'.join(f'[TOS] BOARD_ROW{y}=' + ','.join(turn.NAMES[c] for c in LETTERS[6 * y:6 * y + 6]) for y in range(5))
            text += (f'\n[TOS] SOLVE ms=1 first={max(least, 2)} combos=9\n[TOS] PATH=0,0 1,0\n[TOS] DRY_RUN=1 (no touch sent)\n' if least <= reach else
                     f'\n[TOS] LADDER_WORK states=1 of 9 ms=8001{" stopped_by=time" if reach != 6 else ""} result=not-found\n[TOS] ABORT=first-combos first=2 required=>={least}\n')
            return tb.subprocess.CompletedProcess([], 0, text.encode())
        with patch.object(spin_one, 'time', clock):
            done, line = spin_one.first_batch_search(solve, floor, until)
        return [least for least, _ in asked], re.search(rb'first=(\d+)|ABORT', done.stdout.partition(b'LADDER_WORK')[2] or done.stdout)[0].decode(), line, [seconds for _, seconds in asked]

    def test_the_climb(self):
        """The rules alone first, then upward (review 164, M2): a wave without a path costs one search."""
        self.assertEqual(self.climb(7)[:2], ([0, 3, 4, 5, 6, 7, 8], 'first=7'))
        self.assertEqual(self.climb(2)[:2], ([0, 3], 'first=2'))
        self.assertEqual(self.climb(-1)[:2], ([0], 'ABORT'))
        self.assertEqual(self.climb(5, floor=6)[:2], ([6], 'ABORT'))   # the floor of the user is never undercut
        self.assertEqual(self.climb(7, floor=6)[:2], ([6, 7, 8], 'first=7'))
        most = sum(LETTERS.count(c) // 3 for c in 'wfgldh')
        asked, _, line, _ = self.climb(99)
        self.assertEqual((asked[-1], line.rpartition(', ')[2]), (most, 'every group of the board'))   # no search for one more
        asked = []

        def unknown(options, seconds):   # a rune that the reader does not know: nothing else is asked
            asked.append(options)
            return tb.subprocess.CompletedProcess([], 0, b'[TOS] ABORT=unknown-or-special 0,0:Fire+\n')
        self.assertIn(b'unknown-or-special', spin_one.first_batch_search(unknown, 0, spin_one.time.monotonic() + 9)[0].stdout)
        self.assertEqual(asked, [[]])

    def test_the_words_of_the_climb(self):
        """Review 164, L3: a floor that the search did not find is no floor without a path."""
        self.assertEqual(self.climb(4)[2], 'Grid: the most first-batch combos: the rules alone gave 2, 3+ gave 3, 4+ gave 4, 5+ not found in the time')
        self.assertTrue(self.climb(6)[2].endswith('6+ gave 6, 7+ not found'))   # the search went to its end
        self.assertTrue(self.climb(4, late=(4,))[2].endswith('3+ gave 3, 4+ not found in the time'))
        self.assertTrue(self.climb(-1)[2].endswith(': no plan'))
        self.assertTrue(self.climb(5, floor=6)[2].endswith(': 6+ has no plan'))

    def test_the_one_time_limit(self):
        asked, _, line, seconds = self.climb(9, step=6.0)
        self.assertEqual((asked, seconds), ([0, 3, 4, 5, 6], [26.0, 20.0, 14.0, 8.0, 2.0]))   # each search has the time that is left, and the last one is ended by it
        self.assertEqual(self.climb(9, step=8.5)[0], [0, 3, 4])   # 0.5 s are no time for another search
        self.assertTrue(self.climb(9, step=8.5)[2].endswith(', then the time was over'))
        self.assertEqual(self.climb(9, late=(3,))[:2], ([0, 3], 'first=2'))   # a higher floor that the time ends takes the path away from nobody
        with self.assertRaises(tb.subprocess.TimeoutExpired):   # without any path there is nothing to show: `solver_timeout`
            self.climb(9, late=(0,))
        self.assertEqual(core.named(str(tb.subprocess.TimeoutExpired(['node'], 9))).code, 'solver_timeout')


class Limit(Grid):
    """The app waits 41 s for a plan (review 164, M2: 44.5 s with hard rules). The hand of the clock of the service moves by what each search takes."""
    def plan(self, cost, found, flags=None):
        """(the answer of a plan, [(the floor that a search got, its seconds)], the seconds of the whole call). In the place of the solver each search takes COST seconds (or what it gets) and finds
        nothing; one for which FOUND(its number) is true is the real solver."""
        pool, asked, began = self.bridge.seam.pool, [], self.clock.monotonic()
        real = pool.run

        def run(cmd, *args, timeout=None, **kw):
            if '--spin-frame' not in cmd:
                return real(cmd, *args, timeout=timeout, **kw)
            options = [str(o) for o in cmd[2:]]
            asked.append(([o for o in options if o.startswith('--first-combos=')], timeout))
            self.clock.forward(min(cost, timeout))
            if cost > timeout:
                raise tb.subprocess.TimeoutExpired(cmd, timeout)
            if found(len(asked)):
                return real(cmd, *args, timeout=60, **kw)
            return tb.subprocess.CompletedProcess(cmd, 0, b'[TOS] LADDER_WORK stopped_by=time result=not-found\n[TOS] ABORT=first-wave-have first=2\n')
        with patch.object(pool, 'run', run), patch.dict(self.bridge.speeds, fast=(tb.FEW, tb.FEW)):   # two passes, as the speed that the app takes
            self.app.start(flags=flags or {'--first-wave-have': 'w,f'}, speed='fast')
            return self.app.plan(picture(0.4)), asked, self.clock.monotonic() - began

    def test_no_path_costs_one_search_in_each_pass(self):
        answer, asked, took = self.plan(13.0, lambda n: False)
        self.assertEqual((answer['refused']['code'], [floor for floor, _ in asked]), ('no_plan', [[], []]), answer)   # before: 5+, 4+, 3+ and none, two times
        self.assertLessEqual(took, core.SEARCH_END_S)

    def test_a_path_of_the_last_search_is_shown_and_the_climb_ends_in_time(self):
        for cost, floors in ((13.0, 1), (4.0, 5)):
            with self.subTest(cost):
                answer, asked, took = self.plan(cost, lambda n: n == 2)   # the short search finds nothing, the second one finds a path with the rules alone
                self.assertIn('plan', answer, answer)
                self.assertLessEqual(took, core.SEARCH_END_S)
                self.assertEqual([floor for floor, _ in asked[:2]], [[], []])
                self.assertLessEqual(len(asked) - 2, floors)
                self.assertLessEqual(asked[-1][1], core.SEARCH_END_S - 2 * cost)
        self.assertLess(core.SEARCH_END_S + 5, 35)   # all that is no search took 4.7 s at most on the PC of the owner

    def test_the_limit_counts_from_the_head_of_the_request(self):
        """Review 166, L5: the app counts from the moment when it sends. Here the upload took 5 s of the 28."""
        real = self.bridge._came
        with patch.object(self.bridge, '_came', lambda received, whole, frames: real(received - 5.0, received, frames)):
            answer, asked, took = self.plan(4.0, lambda n: n > 0)
        self.assertIn('plan', answer, answer)
        self.assertGreater(len(asked), 2)
        self.assertLessEqual(took, core.SEARCH_END_S - 5.0)
        self.assertLessEqual(asked[0][1], core.SEARCH_END_S - 5.0)

    def test_a_climb_is_not_cut_because_its_searches_together_take_long(self):
        """Review 166, L4: `ms` is the time of all searches, and the limit is the one of a single search."""
        cut = lambda *seconds: core.Bridge._cut('', ['--search-ms=8000'], *seconds)   # noqa: E731
        self.assertEqual([cut(14.4, 2.1), cut(14.4, 8.0), cut(8.0), cut(2.1)], [dict(limit_ms=8000, ms=ms, cut_by_time=was) for ms, was in ((14400, False), (14400, True), (8000, True), (2100, False))])
        given, real = [], core.Bridge._cut

        def seen(*args):
            given.append(args[2:])
            return real(*args)
        with patch.object(core.Bridge, '_cut', staticmethod(seen)):
            self.app.start(flags={})
            plan = self.app.plan(picture(0.4))
        self.assertGreater(plan['search']['searches'], 1)
        (together, longest), = given
        self.assertTrue(0 < longest < together, given)

    def test_the_limit_holds_for_each_kind_of_two_match(self):
        """Work order 168: runes that clear in twos in every batch, in the first one only, or in each but the first. More combos are possible, so the climb goes on for longer: the one time limit ends it."""
        for value in ('w,h', 'w,h,first', 'w,h,later'):
            with self.subTest(value):
                answer, asked, took = self.plan(4.0, lambda n: n > 1, {'--2-match': value})
                self.assertIn('plan', answer, answer)
                self.assertEqual([floor for floor, _ in asked[:2]], [[], []])
                self.assertGreater(len(asked), 2)
                self.assertLessEqual(took, core.SEARCH_END_S)
                answer, asked, took = self.plan(13.0, lambda n: False, {'--2-match': value})   # no path at all: one search in each pass
                self.assertEqual((answer['refused']['code'], len(asked)), ('no_plan', 2), answer)
                self.assertLessEqual(took, core.SEARCH_END_S)


if __name__ == '__main__':
    unittest.main()
