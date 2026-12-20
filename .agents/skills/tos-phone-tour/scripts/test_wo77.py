"""Work order 77: iced (凍結) against frozen (冰封), and the yellow position brackets (user answers, 2026-12-12).

User, shown the emulator pictures fz01.png and p01.png (emulator tour 2, game 2026.701):
  iced   "six Light runes with white ice crystals over the lower two-thirds, the yellow top still visible; the skill text says Light runes first become 凍結 and at
         the end of the turn get 冰封. My reading: this look is 凍結 = your 'iced' (can still dissolve); 冰封 is 'frozen'." User: "correct".
  brackets "two bottom-corner runes sit inside yellow corner brackets; the skill 符石轉光 says: at the end of the turn every rune of the same kind as the runes at the
         specified positions becomes Light. I believe the brackets mark those specified positions and are only information; the runes inside play normally." User: "correct".

What is tested: the kind recogniser (state_kinds kind iced), the base colour read from the visible top, marks.py position brackets (emulator and real phone frames), the
puzzle-outline detector on bracket frames (node side: phone/test-position-77.js), the STATUS line, turn.mark_info / inspect_cells / PreTouch with and without the answers,
the plan notes, the real Node solver, the docs and the answer-storing script. No device is touched; the answer store is private.
"""
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest.mock import patch

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / 'phone/tools'))
import board_answers
import drag
import known_states
import marks
import review_queue
import special_cells
import state_examples
import state_kinds
import status
import turn
import test_kinds_62 as K
import test_frozen_73 as F

WO77 = HERE / 'fixtures/wo77'
KINDS = ROOT / 'phone/tools/fixtures/state-kinds'
SHOTS = Path(os.environ.get('TOS_SHOTS') or ROOT / 'phone/screenshots')
ORDINARY = special_cells.ORDINARY_HANDLING
MOVABLE = special_cells.MOVABLE_HANDLING
ICED_CELLS = [(4, 0), (1, 1), (5, 1), (0, 2), (4, 3), (5, 4)]   # fz01.png
ICED_CROPS = sorted(p.name for p in KINDS.glob('iced-*.png')) + sorted(p.name for p in KINDS.glob('fz01-iced-*.png')) + sorted(p.name for p in KINDS.glob('wo79-iced-*.png'))   # 13 of work orders 73 and 77, 14 of work order 79
FROZEN_CROPS = sorted(p.name for p in KINDS.glob('frozen-full*.png'))
PHONE_BRACKETS = {'phone-mid-hold': [(0, 0), (0, 1), (1, 0), (2, 2)], 'phone-after-spin': [(0, 2), (0, 3), (3, 4), (4, 3)]}


_REAL_INSPECT = special_cells.inspect


def patient_inspect(frame, timeout=120, detail=False):
    """special_cells.inspect with a long node timeout: the default 10 s can run out when 14 test files share the machine (a refusal, not a finding)."""
    return _REAL_INSPECT(frame, timeout=timeout, detail=detail)


def setUpModule():
    special_cells.inspect = patient_inspect


def tearDownModule():
    special_cells.inspect = _REAL_INSPECT


def native(name):
    """A 1080x2340 frame: the saved board strip (rows 1230-2150) in place, the rest black."""
    frame = np.zeros((2340, 1080, 3), np.uint8)
    frame[1230:2150] = cv2.imread(str(WO77 / f'{name}-board.png'))
    return frame


def small(frame):
    return cv2.resize(frame, (540, 1170), interpolation=cv2.INTER_AREA)


def recognised(frame, state):
    return sorted(c for c, kinds in state_kinds.recognise(frame).cells.items() if any(s.state == state and s.confident for s in kinds))


class IcedKind(unittest.TestCase):
    """state_kinds kind iced: the lower look of frozen with the rune still visible on top."""

    def test_the_six_cells_of_fz01_are_iced_not_frozen_and_nothing_else_is(self):
        for frame in (native('fz01'), small(native('fz01'))):
            self.assertEqual(recognised(frame, 'iced'), sorted(ICED_CELLS))
            self.assertEqual(recognised(frame, 'frozen'), [])
            seen = state_kinds.recognise(frame).cells
            self.assertEqual(sorted(seen), sorted(ICED_CELLS))
            self.assertTrue(all([s.state for s in kinds] == ['iced'] for kinds in seen.values()), seen)
            self.assertIn('partly iced', seen[(4, 0)][0].detail)

    def test_every_iced_crop_is_iced_in_any_cell_and_never_frozen(self):
        self.assertEqual(len(ICED_CROPS), 27)
        for name in ICED_CROPS:
            for cell in ((0, 0), (2, 2), (5, 4)):
                with self.subTest(crop=name, cell=cell):
                    frame = F.with_crop(name, (cell,))
                    self.assertEqual(recognised(frame, 'iced'), [cell])
                    self.assertEqual(recognised(frame, 'frozen'), [])

    def test_the_numbers_of_the_iced_crops_sit_inside_the_limits_with_a_margin(self):
        for name in ICED_CROPS:
            score, (ice, shard, deep, mag, top) = state_kinds.iced_score(cv2.resize(cv2.imread(str(KINDS / name)), (90, 90), interpolation=cv2.INTER_AREA))
            with self.subTest(crop=name):
                self.assertGreaterEqual(score, 1.0)
                self.assertLess(top, state_kinds.FROZEN_TOP_ICE)
                self.assertGreaterEqual(ice, state_kinds.FROZEN_ICE)
            self.assertTrue(state_kinds.is_iced(cv2.imread(str(KINDS / name))))

    def test_the_full_crystals_are_frozen_and_not_iced(self):
        self.assertEqual(len(FROZEN_CROPS), 6)
        for name in FROZEN_CROPS:
            for cell in ((0, 0), (2, 2), (5, 4)):
                with self.subTest(crop=name, cell=cell):
                    frame = F.with_crop(name, (cell,))
                    self.assertEqual(recognised(frame, 'frozen'), [cell])
                    self.assertEqual(recognised(frame, 'iced'), [])
            self.assertLess(state_kinds.iced_score(cv2.resize(cv2.imread(str(KINDS / name)), (90, 90), interpolation=cv2.INTER_AREA))[0], 0.95, name)

    def test_the_other_kinds_and_plain_boards_are_not_iced(self):
        for p in sorted(KINDS.glob('[bs]*.png')):   # sticky glows and glass shields
            self.assertEqual(recognised(F.with_crop(p.name), 'iced'), [], p.name)
        self.assertEqual(recognised(F.plain_frame(), 'iced'), [])
        for name in ('p01', 'phone-mid-hold', 'phone-after-spin'):
            self.assertEqual(recognised(native(name), 'iced'), [], name)
        for name in ('w2', 'w4', 'w6', 'w7', 'w8', 'w9', 'w11'):
            self.assertEqual(recognised(K.frame_of(name), 'iced'), [], name)

    @unittest.skipUnless((SHOTS / 'arena-1209').is_dir(), 'saved frames not found (set TOS_SHOTS)')
    def test_no_false_positive_on_the_plain_boards_of_the_saved_sessions(self):
        hits, counted = [], 0
        for folder in ('arena-1209', 'arena-t1', 'relic-run'):
            for path in sorted((SHOTS / folder).glob('*.ref.raw'))[::6]:
                counted += 1
                hits += [(path.name, c) for c in recognised(drag.raw_frame(path.read_bytes()), 'iced')]
        self.assertGreater(counted, 15)
        self.assertEqual(hits, [])

    @unittest.skipUnless((SHOTS / 'relics-20261204-1121/rank1').is_dir(), 'saved frames not found (set TOS_SHOTS)')
    def test_the_user_labelled_iced_frame_of_the_relic_run_shows_iced_runes(self):
        """t2.png is the frame of the user's labels fire:iced and heart:iced (2026-12-06): partly iced runes, and (work order 73) no frozen one."""
        t2 = cv2.resize(cv2.imread(str(SHOTS / 'relics-20261204-1121/rank1/t2.png')), (540, 1170), interpolation=cv2.INTER_AREA)
        self.assertGreaterEqual(len(recognised(t2, 'iced')), 5)
        self.assertEqual(recognised(t2, 'frozen'), [])


class BaseColour(unittest.TestCase):
    """The colour of an iced rune is read from its visible top (marks.base_colour iced=True)."""

    def test_the_six_light_runes_of_fz01(self):
        frame = small(native('fz01'))
        for cell in ICED_CELLS:
            self.assertEqual(marks.base_colour(frame, *cell, iced=True), 'Light', cell)

    def test_the_saved_iced_crops_of_five_colours(self):
        expected = {'iced-dark.png': 'Dark', 'iced-fire.png': 'Fire', 'iced-fire-skull.png': 'Fire', 'iced-light.png': 'Light', 'iced-water.png': 'Water', 'iced-wood.png': 'Wood'}
        for name, colour in expected.items():
            frame = F.with_crop(name, ((2, 2),))
            with self.subTest(crop=name):
                self.assertEqual(marks.base_colour(frame, 2, 2, iced=True), colour)

    def test_the_default_read_is_unchanged(self):
        frame = F.plain_frame()
        for cell in ((0, 0), (3, 3)):
            self.assertEqual(marks.base_colour(frame, *cell), marks.base_colour(frame, *cell, iced=False))


class Position(unittest.TestCase):
    """marks.py: yellow corner brackets."""

    def test_p01_has_two_bracket_cells_with_their_colour(self):
        self.assertEqual(marks.position_cells(small(native('p01'))), {(0, 4), (5, 4)})
        self.assertEqual(marks.find_position(small(native('p01'))), {(0, 4): 'Dark', (5, 4): 'Heart'})
        found = marks.analyse(small(native('p01')))
        self.assertEqual(found.position, {(0, 4): 'Dark', (5, 4): 'Heart'})
        self.assertTrue({(0, 4), (5, 4)} <= found.explained())
        self.assertEqual((found.go, found.end, found.skulls, found.noentry, found.locked), (None, None, set(), {}, {}))

    def test_real_phone_frames_show_the_same_brackets(self):
        for name, cells in PHONE_BRACKETS.items():
            self.assertEqual(sorted(marks.position_cells(small(native(name)))), cells, name)

    def test_other_frames_have_none(self):
        self.assertEqual(marks.position_cells(small(native('fz01'))), set())
        self.assertEqual(marks.position_cells(F.plain_frame()), set())
        for name in ('w2', 'w4', 'w6', 'w7', 'w8', 'w9', 'w11'):
            self.assertEqual(marks.position_cells(K.frame_of(name)), set(), name)
        for p in sorted(KINDS.glob('*.png')):
            if not p.name.startswith('position'):
                self.assertEqual(marks.position_cells(F.with_crop(p.name)), set(), p.name)   # sticky, blessed, frozen, iced: none is a bracket

    def test_a_crop_with_brackets_is_found_in_any_cell(self):
        for cell in ((0, 0), (2, 2), (5, 4)):
            self.assertEqual(marks.position_cells(F.with_crop('position-heart-p01-54.png', (cell,))), {cell})

    def test_two_corners_are_no_bracket(self):
        frame = F.with_crop('position-heart-p01-54.png', ((2, 2),))
        board = frame[620:1070]
        tile = board[180:270, 180:270]
        tile[:, :45] = np.array([40, 30, 20], np.uint8)   # wipe the left half: two corners are left
        self.assertEqual(marks.position_cells(frame), set())

    @unittest.skipUnless((SHOTS / 'arena-1209').is_dir(), 'saved frames not found (set TOS_SHOTS)')
    def test_no_false_positive_on_the_saved_sessions(self):
        """Measured on every png of phone/screenshots (8,723 board frames of 540x1170 and 1080x2340): 27 frames have brackets, all of them real (the two phone
        examples above); none in arena-1209, arena-t1, relic-run, relic-usb, relic-20261208 or the emulator tours. Here: a sample of those folders."""
        counted, hits = 0, []
        for folder in ('arena-1209', 'arena-t1', 'relic-run', 'relic-usb-20261205-124239', 'relic-20261208-034151'):
            files = sorted((SHOTS / folder).glob('*.png'))[::40]
            for path in files:
                frame = cv2.imread(str(path))
                if frame is None or frame.shape not in ((1170, 540, 3), (2340, 1080, 3)):
                    continue
                counted += 1
                hits += [(path.name, c) for c in marks.position_cells(small(frame) if frame.shape[0] == 2340 else frame)]
        self.assertGreater(counted, 20)
        self.assertEqual(hits, [])

    @unittest.skipUnless((SHOTS / '20260710-145029_mid-hold.png').is_file(), 'saved frames not found (set TOS_SHOTS)')
    def test_the_saved_phone_frames_themselves(self):
        for name, cells in (('20260710-145029_mid-hold.png', PHONE_BRACKETS['phone-mid-hold']), ('20260712-173320_after-spin.png', PHONE_BRACKETS['phone-after-spin'])):
            self.assertEqual(sorted(marks.position_cells(small(cv2.imread(str(SHOTS / name))))), cells, name)


class Outline(unittest.TestCase):
    """The puzzle-outline gate of the reader (autospin.js, node) on bracket frames: no ABORT, the real outline stays (algorithm: phone/test-position-77.js)."""

    def test_the_bracket_frames_are_no_puzzle(self):
        for name in ('p01', 'phone-mid-hold', 'phone-after-spin'):
            for frame in (native(name), small(native(name))):
                with self.subTest(frame=name, shape=frame.shape):
                    seen = special_cells.inspect(frame, detail=True)
                    self.assertNotEqual(seen, 'puzzle')   # no outline: the reader goes on to the cells
                    if name == 'p01':
                        self.assertIsNone(seen)           # all 30 cells are plain runes (the other two frames carry thorn and curse marks of their own waves)

    def test_the_reader_names_the_brackets_in_the_plan_log(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / 'plan.log'
            turn.dry(small(native('p01')), ['--max-path=6', '--beam=60'], 60, log)
            text = log.read_text(encoding='utf-8-sig')
        self.assertRegex(text, r'(?m)^\[TOS\] POSITION_CELLS=0,4 5,4 \(yellow position brackets: information only')
        self.assertNotIn('puzzle_outline', text)

    @unittest.skipUnless((SHOTS / 'relic-run/w9ref.png').is_file(), 'saved frames not found (set TOS_SHOTS)')
    def test_the_real_outline_of_the_relic_run_is_still_refused_with_and_without_a_bracket_next_to_it(self):
        frame = cv2.imread(str(SHOTS / 'relic-run/w9ref.png'))
        self.assertEqual(special_cells.inspect(frame, detail=True), 'puzzle')
        painted = frame.copy()
        for x, y in ((0, 4), (5, 0), (3, 4), (1, 3)):   # yellow corner blocks around four cells, some of them next to the outline (mask 1,0 1,1 1,2 2,2 3,2)
            for dx, dy in ((2, 2), (76, 2), (2, 76), (76, 76)):
                painted[620 + 90 * y + dy:620 + 90 * y + dy + 12, 90 * x + dx:90 * x + dx + 12] = (13, 168, 175)
        self.assertEqual(sorted(marks.position_cells(painted)), [(0, 4), (1, 3), (3, 4), (5, 0)])
        self.assertEqual(special_cells.inspect(painted, detail=True), 'puzzle')   # the outline is not hidden by the brackets (it stays refused as before)

    def test_node_tests_of_the_outline(self):
        import subprocess
        done = subprocess.run(['node', str(ROOT / 'phone/test-position-77.js')], capture_output=True, text=True, timeout=120)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn('checks passed', done.stdout)


class Status(unittest.TestCase):
    def test_p01_is_ordinary_with_the_position_marks(self):
        board, marks_text = status.read_board(small(native('p01')))
        self.assertEqual((board, marks_text), ('ordinary', 'position:0,4+5,4'))

    def test_fz01_names_the_six_iced_cells(self):
        board, marks_text = status.read_board(small(native('fz01')))
        self.assertEqual(board, 'special:' + '+'.join(f'iced@{x},{y}' for x, y in sorted(ICED_CELLS, key=lambda c: (c[1], c[0]))))
        self.assertIsNone(marks_text)
        self.assertNotIn('frozen', board)

    def test_the_line_carries_the_marks_text(self):
        data = dict(status.UNKNOWN, warnings=[], hp=(10, 10), enemy_cd=[1], cd_complete=True)
        text = status.line(data, board='ordinary', marks='position:0,4+5,4')
        self.assertTrue(text.endswith('marks=position:0,4+5,4'), text)
        self.assertIn('board=ordinary', text)

    def test_a_skull_and_brackets_are_both_named(self):
        frame = F.with_crop('position-heart-p01-54.png', ((5, 4),))
        board, marks_text = status.read_board(frame)
        self.assertEqual(board, 'ordinary')
        self.assertEqual(marks_text, 'position:5,4')


class Stored(F.Crops180, K.Answers):
    """The answers of 2026-12-12 (stored as the pane form stores them) and the gates that need them."""

    ICED = ('iced', 'light', 'must clear', 'fz01-iced-40.png')
    POSITION = ('position', 'heart', ORDINARY, 'position-heart-p01-54.png')

    def runTest(self):   # K.Answers is a helper base; this class has its own tests
        pass

    def setUp(self):
        super().setUp()
        self.patch = patch.object(board_answers, 'review_dir', lambda review=None: self.review)
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def frame(self, iced=((2, 2),), position=()):
        frame = F.plain_frame()
        for cell in iced:
            frame = F.with_crop('fz01-iced-40.png', (cell,), frame)
        for cell in position:
            frame = F.with_crop('position-heart-p01-54.png', (cell,), frame)
        return frame

    # ---- turn.mark_info
    def test_without_the_answer_the_turn_stops_and_names_it(self):
        with self.assertRaisesRegex(turn.Stop, r'iced_answer_missing:2,2: no user answer for the state iced'):
            turn.mark_info(self.frame())
        with self.assertRaisesRegex(turn.Stop, r'position_answer_missing:5,4: no user answer for the state position'):
            turn.mark_info(self.frame(iced=(), position=((5, 4),)))

    def test_a_handling_that_does_not_let_it_dissolve_stops(self):
        for n, handling in enumerate(('do not touch', 'must not clear', MOVABLE)):
            self.review = self.data / f'review-{n}'
            self.answer('iced', 'light', handling, 'fz01-iced-40.png')
            with self.subTest(handling=handling), self.assertRaisesRegex(turn.Stop, 'iced_answer_missing.*handling'):
                turn.mark_info(self.frame())

    def test_position_needs_the_ordinary_handling(self):
        self.answer('position', 'heart', 'do not touch', 'position-heart-p01-54.png')
        with self.assertRaisesRegex(turn.Stop, 'position_answer_missing.*the user answered the handling "do not touch"'):
            turn.mark_info(self.frame(iced=(), position=((5, 4),)))

    def test_with_the_answers_both_play_as_their_colour(self):
        self.answer(*self.ICED)
        self.answer(*self.POSITION)
        info = turn.mark_info(self.frame(position=((5, 4),)))
        self.assertEqual(info['exempt'], {})   # round 2: not exempt, ordinary() compares them with soft_masks
        self.assertEqual(info['plain'], {(2, 2): 'Light', (5, 4): 'Heart'})
        self.assertEqual(info['soft'], {(2, 2): 'iced', (5, 4): 'position'})
        self.assertEqual(info['flags'], ['--mark-cells=2,2:l+5,4:h'])
        self.assertEqual((info['route'], info['locked'], info['blocked']), (None, [], []))
        text = ' | '.join(info['notes'])
        self.assertIn('2,2', text); self.assertIn('usually wanted', text); self.assertIn('not forced', text)
        self.assertIn('position brackets at 5,4', text); self.assertIn('符石轉光', text); self.assertIn('not a solver constraint', text)

    def test_every_old_iced_handling_that_lets_the_rune_dissolve_is_accepted(self):
        for n, handling in enumerate(special_cells.ICED_HANDLINGS):
            self.review = self.data / f'review{n}'
            self.answer('iced', 'light', handling, 'fz01-iced-40.png')
            with self.subTest(handling=handling):
                self.assertEqual(turn.mark_info(self.frame())['plain'], {(2, 2): 'Light'})

    def test_the_old_answers_of_2026_12_06_count(self):
        """fire:iced and heart:iced (must clear) are answers for the state: one more answer with another cell and colour gives no conflict."""
        self.answer('iced', 'heart', 'must clear', 'iced-heart.png')
        self.answer('iced', 'fire', 'must clear', 'iced-fire.png')
        self.assertEqual(turn.mark_info(self.frame())['plain'], {(2, 2): 'Light'})
        self.assertTrue(special_cells.iced_answered(self.review)[0])

    def test_info_marks_for_the_single_move_tool(self):
        """spin_one.py uses info_marks and with_info_cells: the cells go to --mark-cells and are never enhanced runes."""
        self.assertEqual(turn.info_marks(F.plain_frame()), ({}, [], {}))
        with self.assertRaisesRegex(turn.Stop, 'iced_answer_missing'):
            turn.info_marks(self.frame())
        self.answer(*self.ICED); self.answer(*self.POSITION)
        cells, notes, kinds = turn.info_marks(self.frame(position=((5, 4),)))
        self.assertEqual(cells, {(2, 2): 'Light', (5, 4): 'Heart'})
        self.assertEqual(kinds, {(2, 2): 'iced', (5, 4): 'position'})
        self.assertEqual(len(notes), 2)
        self.assertEqual(turn.with_info_cells(['--first-wave-have-enhanced=w', '--mark-cells=0,0:w'], cells),
                         ['--first-wave-have-enhanced=w', '--mark-cells=0,0:w+2,2:l+5,4:h'])
        self.assertEqual(turn.with_info_cells(['--beam=10'], cells), ['--beam=10', '--mark-cells=2,2:l+5,4:h'])
        self.assertEqual(turn.with_info_cells(['--beam=10'], {}), ['--beam=10'])
        self.assertEqual(turn.merge_mark_cells(['--first-wave-have-enhanced=w'], {}), ['--first-wave-have-enhanced=w'])

    def test_a_plain_board_is_unchanged(self):
        info = turn.mark_info(F.plain_frame())
        self.assertEqual((info['exempt'], info['plain'], info['soft'], info['flags'], info['notes']), ({}, {}, {}, [], []))

    # ---- the planner and the pre-touch checks
    def plan(self, frame, info):
        log = self.data / 'plan.log'
        path, labels = turn.dry(frame, turn.solver_flags(info['flags'] + ['--beam=100', '--max-path=10'], 12, 12, False, {}), 90, log)   # typed beam and max-path: no combo policy (its wall-clock budget fails under load)
        text = log.read_text(encoding='utf-8-sig')
        return path, labels, text

    def test_the_plan_plays_the_cells_as_their_colour_and_check_marked_plan_agrees(self):
        self.answer(*self.ICED); self.answer(*self.POSITION)
        frame = self.frame(position=((5, 4),))
        info = turn.mark_info(frame)
        path, labels, text = self.plan(frame, info)
        self.assertEqual((labels[2 * 6 + 2], labels[4 * 6 + 5]), ('Light', 'Heart'))
        self.assertRegex(text, r'(?m)^\[TOS\] MARK_CELLS=2,2:l 5,4:h')
        record = {}
        turn.check_marked_plan(info, path, labels, text, record)
        self.assertEqual(record['marks']['cells'], {'2,2': 'Light', '5,4': 'Heart'})
        bad = list(labels); bad[2 * 6 + 2] = 'Dark'
        with self.assertRaisesRegex(turn.Stop, 'plan_colour_differs_under_mark:2,2'):
            turn.check_marked_plan(info, path, bad, text, {})

    def pretouch(self, frame, text, route, answers=()):
        for args in answers:
            self.answer(*args)
        ref = self.data / 'ref.png'
        cv2.imwrite(str(ref), frame)
        return special_cells.PreTouch(ref, review=self.review, route=route, plan_text=text, inspector=patient_inspect)

    def test_pretouch_accepts_with_the_answers_and_logs_the_notes(self):
        self.answer(*self.ICED); self.answer(*self.POSITION)
        frame = self.frame(position=((5, 4),))
        path, labels, text = self.plan(frame, turn.mark_info(frame))
        pre = self.pretouch(frame, text, path)
        pre.preflight()
        joined = '\n'.join(pre.notes)
        self.assertIn('cell 2,2: partly iced', joined); self.assertIn('the user answered iced (must clear)', joined); self.assertIn('usually wanted', joined)
        self.assertIn('position brackets at 5,4', joined); self.assertIn('the user answered position', joined)
        pre.veto(frame)   # the live frame is checked the same way

    def test_pretouch_refuses_without_the_answers(self):
        frame = self.frame(position=((5, 4),))
        path, labels, text = self.plan(frame, {'flags': ['--mark-cells=2,2:l+5,4:h']})
        with self.assertRaisesRegex(special_cells.Refused, 'no user answer for the state iced'):
            self.pretouch(frame, text, path).preflight()
        self.answer(*self.ICED)
        with self.assertRaisesRegex(special_cells.Refused, 'no user answer for the state position'):
            self.pretouch(frame, text, path).preflight()
        self.answer(*self.POSITION)
        self.pretouch(frame, text, path).preflight()

    def test_pretouch_refuses_a_handling_that_does_not_let_it_dissolve(self):
        self.answer('iced', 'light', 'do not touch', 'fz01-iced-40.png')
        frame = self.frame()
        path, labels, text = self.plan(frame, {'flags': ['--mark-cells=2,2:l']})
        with self.assertRaisesRegex(special_cells.Refused, 'handling "do not touch", but an iced rune can be dissolved'):
            self.pretouch(frame, text, path).preflight()

    def test_pretouch_refuses_a_plan_with_another_colour_under_the_mark(self):
        self.answer(*self.ICED); self.answer(*self.POSITION)
        frame = self.frame(position=((5, 4),))
        path, labels, text = self.plan(frame, turn.mark_info(frame))
        wrong = re.sub(r'(?m)^(\[TOS\] BOARD_ROW2=\w+,\w+,)Light', r'\1Dark', text)
        self.assertNotEqual(wrong, text)
        with self.assertRaisesRegex(special_cells.Refused, 'The plan has d at .*2, 2.* but the rune under the mark is Light'):
            self.pretouch(frame, wrong, path).preflight()
        wrong = re.sub(r'(?m)^(\[TOS\] BOARD_ROW4=(?:\w+,){5})Heart', r'\1Dark', text)
        self.assertNotEqual(wrong, text)
        with self.assertRaisesRegex(special_cells.Refused, 'but the rune under the mark is Heart'):
            self.pretouch(frame, wrong, path).preflight()

    def test_the_post_release_read_accepts_the_marked_cells(self):
        """inspect_cells: the same cells are refused without the answers and read as ordinary colours with them (no gallery match for their pixels)."""
        frame = self.frame(position=((5, 4),))
        with self.assertRaises(turn.Stop):
            turn.inspect_cells(frame, turn.atlas(), 60)
        self.answer(*self.ICED); self.answer(*self.POSITION)
        labels = turn.inspect_cells(frame, turn.atlas(), 60)
        self.assertEqual((labels[2 * 6 + 2], labels[4 * 6 + 5]), ('Light', 'Heart'))

    def test_the_old_reader_hand_over_called_one_cell_fire_plus(self):
        """Today's fault, kept as evidence: on fz01 the reader flags the six iced cells as `Fire+` (a shield look) and turn.py had no word for them."""
        flagged = special_cells.inspect(small(native('fz01')))
        self.assertEqual(sorted((x, y) for x, y, _ in flagged), sorted(ICED_CELLS))
        self.assertEqual({label for _, _, label in flagged}, {'Fire+'})
        self.answer(*self.ICED)
        pre = self.pretouch(small(native('fz01')), '', None)
        # the planner passes the colour (Light) under the mark: a plan without the board rows cannot check it, the pre-touch accepts the six cells only with the
        # answer and a plain frame of the colours; here the plan has no BOARD_ROW lines, so no colour check is made and every cell is accepted with a note
        pre.preflight()
        self.assertEqual(len([n for n in pre.notes if 'partly iced' in n]), 6)


def paste(frame, crop, cell):
    """FRAME (540x1170) with CROP (any size, BGR) scaled into the cell CELL."""
    frame = frame.copy()
    x, y = cell
    frame[620 + 90 * y:620 + 90 * (y + 1), 90 * x:90 * (x + 1)] = cv2.resize(crop, (90, 90), interpolation=cv2.INTER_AREA)
    return frame


def with_brackets(crop):
    """CROP (any size) with the four olive-yellow corner blocks of a position bracket painted on it (as in p01.png: 175,168,13 RGB, about a sixth of the cell)."""
    crop = cv2.resize(crop, (180, 180), interpolation=cv2.INTER_CUBIC)
    for ys in (slice(2, 34), slice(146, 178)):
        for xs in (slice(0, 34), slice(146, 180)):
            crop[ys, xs] = (13, 168, 175)
    return crop


def phone_cell(name, cell):
    """The 180x180 cell CELL of the real phone frame NAME (fixtures/wo77)."""
    x, y = cell
    return native(name)[1240 + 180 * y:1240 + 180 * (y + 1), 180 * x:180 * (x + 1)]


def blend(a, b, share):
    return (a.astype(np.float32) * (1 - share) + b.astype(np.float32) * share).astype(np.uint8)


class IceLooks(unittest.TestCase):
    """Round 2, H1: a look between iced and frozen is neither: it refuses. Frozen is never read as iced."""

    CRYSTALS = [cv2.resize(cv2.imread(str(KINDS / n)), (90, 90), interpolation=cv2.INTER_AREA) for n in FROZEN_CROPS]
    ICED = cv2.resize(cv2.imread(str(KINDS / 'iced-light.png')), (90, 90), interpolation=cv2.INTER_AREA)
    EXEMPLARS = state_kinds.Exemplars()

    def states(self, crop):
        frame = paste(F.plain_frame(), crop, (2, 2))
        return [s.state for s in state_kinds.recognise(frame, self.EXEMPLARS).cells.get((2, 2), [])]

    def test_a_dimmed_crystal_is_never_iced(self):
        for n, crystal in enumerate(self.CRYSTALS):
            for dim in (0.95, 0.9, 0.85, 0.8):
                with self.subTest(crystal=n, dim=dim):
                    self.assertNotIn('iced', self.states((crystal * dim).astype(np.uint8)))

    def test_a_crystal_with_a_little_rune_on_top_is_never_iced(self):
        for n, crystal in enumerate(self.CRYSTALS):
            for rows in (10, 20, 26):
                top = crystal.copy()
                top[:rows] = self.ICED[:rows]
                with self.subTest(crystal=n, rows=rows):
                    self.assertNotIn('iced', self.states(top))

    def test_the_blend_series_never_reads_a_mostly_frozen_look_as_iced(self):
        for n, crystal in enumerate(self.CRYSTALS):
            for share in (0.1, 0.2, 0.3):
                with self.subTest(crystal=n, iced_share=share):
                    self.assertNotIn('iced', self.states(blend(crystal, self.ICED, share)))
        seen = {state for crystal in self.CRYSTALS for share in (0.1, 0.2, 0.3, 0.5) for state in self.states(blend(crystal, self.ICED, share))}
        self.assertIn('unclear_ice', seen)   # the zone between the two looks exists and has a name

    # ---- work order 79 (review 77 M1 and M2): the real boundary, measured on every iced crop
    ALL_ICED = [(n, cv2.resize(cv2.imread(str(KINDS / n)), (90, 90), interpolation=cv2.INTER_AREA)) for n in ICED_CROPS]

    @staticmethod
    def look(crop):
        return state_kinds.ice_look(crop)

    def test_no_blend_of_a_crystal_with_any_iced_crop_reads_iced_up_to_30_percent_rune(self):
        """Measured (work order 79, 6 crystals x 27 crops, steps of 5 %): the first share at which a blend reads iced is 35 % (it was 35 % before the Heart fix:
        the pale-pink gate does not move it). Up to 30 % rune is never iced; between 10 % and 60 % the look is mostly unclear_ice or frozen."""
        seen = set()
        for n, crystal in enumerate(self.CRYSTALS):
            for name, iced in self.ALL_ICED:
                for share in (0.05, 0.1, 0.15, 0.2, 0.25, 0.3):
                    state = self.look(blend(crystal, iced, share))
                    seen.add(state)
                    self.assertNotEqual(state, 'iced', (n, name, share))
        self.assertIn('unclear_ice', seen)   # the zone between the two looks exists and has a name

    def test_the_rows_of_an_iced_rune_on_a_crystal_that_read_iced_start_at_25(self):
        """Measured: pasting the top rows of any iced crop on any crystal reads iced from 25 rows (of 90) on, at the latest at 34; with fewer rows never."""
        for crystal in self.CRYSTALS:
            for name, iced in self.ALL_ICED:
                for rows in range(0, 24):
                    top = crystal.copy()
                    top[:rows] = iced[:rows]
                    self.assertNotEqual(self.look(top), 'iced', (name, rows))

    def test_the_real_hearts_sit_well_inside_the_colour_limit_and_every_colour_has_a_margin_of_10_percent(self):
        """Review 77 M2: the real iced Hearts (t2.png, the post frame) were ON the colour limit (0.38-0.42 of 0.40); with the pale pink counted: 0.51-0.56.
        Every base colour (frames of the real phone and the emulator) is at least 10 % above the limit; the crystals stay at or below 0.39."""
        hearts = [n for n in ICED_CROPS if n.startswith('wo79-iced-heart')]
        self.assertEqual(len(hearts), 7)
        for name in hearts:
            cell = dict(self.ALL_ICED)[name]
            with self.subTest(crop=name):
                self.assertGreaterEqual(state_kinds.iced_colour(cell), 1.2 * state_kinds.ICED_COLOUR_MIN)
                self.assertEqual(self.states(cell), ['iced'])
        for name, cell in self.ALL_ICED:
            with self.subTest(crop=name):
                self.assertGreaterEqual(state_kinds.iced_colour(cell), 1.1 * state_kinds.ICED_COLOUR_MIN, name)
        for n, crystal in enumerate(self.CRYSTALS):
            self.assertLessEqual(state_kinds.iced_colour(crystal), 0.39, n)

    def test_the_seven_light_runes_of_p0_have_the_numbers_of_fz01(self):
        """tour3 p0.png: seven iced Light runes, the same look as the six of fz01.png: ice 0.47-0.49, shard 0.07-0.08, deep 0.07, texture 207-208, top 0.08, middle 0.00, colour 0.61-0.62."""
        for name in [n for n in ICED_CROPS if n.startswith('wo79-iced-light-p0')]:
            score, (ice, shard, deep, mag, top) = state_kinds.iced_score(dict(self.ALL_ICED)[name])
            with self.subTest(crop=name):
                self.assertTrue(0.46 <= ice <= 0.50 and 0.06 <= shard <= 0.09 and 0.06 <= deep <= 0.08 and 205 <= mag <= 210 and 0.07 <= top <= 0.09, (ice, shard, deep, mag, top))
                self.assertLessEqual(state_kinds.iced_mid(dict(self.ALL_ICED)[name]), 0.01)
                self.assertTrue(0.60 <= state_kinds.iced_colour(dict(self.ALL_ICED)[name]) <= 0.64)
                self.assertGreaterEqual(score, 1.08)

    def test_the_unclear_look_stops_the_turn_and_the_pre_touch_and_is_named_in_status(self):
        crop = (self.CRYSTALS[3] * 0.85).astype(np.uint8)
        frame = paste(F.plain_frame(), crop, (2, 2))
        self.assertEqual(self.states(crop), ['unclear_ice'])
        with self.assertRaisesRegex(turn.Stop, 'ice_look_unclear:2,2'):
            turn.iced_cells(frame)
        with self.assertRaisesRegex(turn.Stop, 'ice_look_unclear:2,2'):
            turn.mark_info(frame)
        ref = Path(tempfile.mkdtemp()) / 'ref.png'
        self.addCleanup(__import__('shutil').rmtree, ref.parent, True)   # work order 106 (issue #74)
        cv2.imwrite(str(ref), frame)
        with self.assertRaisesRegex(special_cells.Refused, 'neither clearly iced .* nor clearly frozen'):
            special_cells.PreTouch(ref, review=ref.parent / 'none', inspector=patient_inspect).preflight()
        board, _ = status.read_board(frame)
        self.assertIn('ice?@2,2', board)

    def test_the_real_crops_keep_their_kind(self):
        for crystal in self.CRYSTALS:
            self.assertEqual(self.states(crystal), ['frozen'])
        for name in ICED_CROPS:
            self.assertEqual(self.states(cv2.resize(cv2.imread(str(KINDS / name)), (90, 90), interpolation=cv2.INTER_AREA)), ['iced'], name)


class Round2(F.Crops180, K.Answers):
    """Review round 1: the rune inside a bracket or under ice is judged as usual (M2), the evidence frames pass the turn loop's cell inspection (M3)."""

    def runTest(self):
        pass

    def setUp(self):
        super().setUp()
        patcher = patch.object(board_answers, 'review_dir', lambda review=None: self.review)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.answer('iced', 'light', 'must clear', 'fz01-iced-40.png')
        self.answer('position', 'heart', ORDINARY, 'position-heart-p01-54.png')
        self.atlas = turn.atlas()

    def stops(self, frame, pattern='unknown_or_special_cell|cells_refused'):
        with self.assertRaisesRegex(turn.Stop, pattern):
            turn.inspect_cells(frame, self.atlas, 90)

    # ---- M3: the evidence frames of the order pass with the stored answers
    def test_the_evidence_frames_pass_the_cell_inspection_with_both_answers(self):
        for name in ('p01', 'fz01'):
            labels = turn.inspect_cells(small(native(name)), self.atlas, 90)
            self.assertEqual(len(labels), 30, name)
            self.assertTrue(all(label in turn.NAMES.values() for label in labels), name)
        labels = turn.inspect_cells(small(native('fz01')), self.atlas, 90)
        for x, y in ICED_CELLS:
            self.assertEqual(labels[6 * y + x], 'Light')   # the six iced Light runes play as Light
        labels = turn.inspect_cells(small(native('p01')), self.atlas, 90)
        self.assertEqual((labels[6 * 4 + 0], labels[6 * 4 + 5]), ('Dark', 'Heart'))

    def test_without_the_answers_the_evidence_frames_stop(self):
        self.review = self.data / 'empty'
        with self.assertRaisesRegex(turn.Stop, 'iced_answer_missing'):
            turn.inspect_cells(small(native('fz01')), self.atlas, 90)
        with self.assertRaisesRegex(turn.Stop, 'position_answer_missing'):
            turn.inspect_cells(small(native('p01')), self.atlas, 90)

    def test_the_spill_of_a_bracket_is_left_out_for_the_neighbour_only(self):
        """The neighbour of a bracket cell passes; a damaged neighbour still stops (the strip is only 8 px)."""
        frame = small(native('p01'))
        turn.inspect_cells(frame, self.atlas, 90)
        damaged = frame.copy()
        damaged[620 + 90 * 4 + 20:620 + 90 * 4 + 40, 90 + 30:90 + 60] = (0, 0, 255)   # a red patch inside cell 1,4, next to the bracket cell 0,4
        self.stops(damaged)

    def test_the_rune_inside_a_bracket_is_judged_as_usual(self):
        frame = paste(F.plain_frame(), cv2.imread(str(KINDS / 'position-heart-p01-54.png')), (2, 2))
        turn.inspect_cells(frame, self.atlas, 90)
        for rows in ((40, 52), (24, 34)):   # a stripe over the middle of the rune: not a corner block, not the glow
            damaged = frame.copy()
            damaged[620 + 180 + rows[0]:620 + 180 + rows[1], 180 + 15:180 + 75] = (30, 30, 30)
            with self.subTest(rows=rows):
                self.stops(damaged)

    # ---- M2: another mark under a bracket is not covered by the answer for position
    def test_real_phone_cells_with_a_bracket_and_another_mark_stop(self):
        for name, cell in (('phone-mid-hold', (0, 1)), ('phone-mid-hold', (0, 0)), ('phone-after-spin', (0, 2)), ('phone-after-spin', (4, 3))):
            frame = paste(F.plain_frame(), phone_cell(name, cell), (2, 2))
            with self.subTest(frame=name, cell=cell):
                self.assertEqual(marks.position_cells(frame), {(2, 2)})
                self.stops(frame)

    def test_the_saved_examples_of_other_states_with_painted_brackets_stop(self):
        examples = {state: cv2.imread(str(ROOT / f'phone/tools/fixtures/review-states/{state}.png')) for state in ('weathered', 'edge_no_clear', 'bubble', 'shocked')}   # work order 85: not 'race_mark' either: its saved example is a race badge (kind race_badge), a known kind that plays as its base colour; not 'enhanced': an enhanced rune plays as its base colour and rule c (the cell model) may accept it, with or without brackets
        examples['pandora skull'] = cv2.imread(str(HERE / 'fixtures/turn-pandora-light.png'))   # the real skull of the phone
        for state, example in examples.items():
            frame = paste(F.plain_frame(), with_brackets(example), (2, 2))
            with self.subTest(state=state):
                self.assertEqual(marks.position_cells(frame), {(2, 2)})
                self.stops(frame, 'unknown_or_special_cell|cells_refused|mark_colour_unreadable|position_other_mark')

    def test_pre_touch_refuses_a_bracket_cell_that_the_reader_flags(self):
        frame = paste(F.plain_frame(), phone_cell('phone-mid-hold', (0, 1)), (2, 2))
        ref = self.data / 'ref.png'
        cv2.imwrite(str(ref), frame)
        pre = special_cells.PreTouch(ref, review=self.review, route=None, plan_text='', inspector=patient_inspect)
        with self.assertRaisesRegex(special_cells.Refused, 'carries another mark'):
            pre.preflight()

    def test_an_iced_rune_with_a_skull_is_not_covered_by_the_iced_answer(self):
        skull = cv2.imread(str(HERE / 'fixtures/turn-frozen-skull.png'))
        frame = paste(F.plain_frame(), skull, (2, 2))
        self.assertEqual(recognised(frame, 'iced'), [(2, 2)])
        with self.assertRaisesRegex(turn.Stop, 'iced_other_mark:2,2'):
            turn.mark_info(frame)
        ref = self.data / 'ref.png'
        cv2.imwrite(str(ref), frame)
        with self.assertRaisesRegex(special_cells.Refused, 'another mark'):
            special_cells.PreTouch(ref, review=self.review, route=None, plan_text='', inspector=patient_inspect).preflight()
        self.stops(frame, 'iced_other_mark')

    def test_status_keeps_a_bracket_cell_with_another_flag_special(self):
        board, marks_text = status.read_board(small(native('phone-mid-hold')))
        self.assertTrue(board.startswith('special:'))
        for cell in ('0,0', '0,1'):   # thorn cells inside brackets
            self.assertIn(cell, board)
        self.assertEqual(marks_text, 'position:1,0+2,2')

    # ---- L1
    def test_an_iced_rune_inside_brackets_reads_its_colour_from_the_top(self):
        crop = with_brackets(cv2.imread(str(KINDS / 'fz01-iced-40.png')))
        frame = paste(F.plain_frame(), crop, (2, 2))
        self.assertEqual(marks.position_cells(frame), {(2, 2)})
        self.assertEqual(recognised(frame, 'iced'), [(2, 2)])
        info = turn.mark_info(frame)
        self.assertEqual((info['plain'], info['soft']), ({(2, 2): 'Light'}, {(2, 2): 'both'}))
        self.assertEqual(info['flags'], ['--mark-cells=2,2:l'])

    # ---- L4
    def test_the_reader_and_marks_py_must_see_the_same_bracket_cells(self):
        frame = small(native('p01'))
        turn.check_position_cells('[TOS] POSITION_CELLS=0,4 5,4 (yellow position brackets)\n', frame)
        for text in ('', '[TOS] POSITION_CELLS=0,4 (x)\n', '[TOS] POSITION_CELLS=0,4 5,4 4,4 (x)\n'):
            with self.subTest(text=text), self.assertRaisesRegex(turn.Stop, 'position_cells_differ'):
                turn.check_position_cells(text, frame)
        turn.check_position_cells('', F.plain_frame())
        turn.check_position_cells('', native('p01'))   # a native frame is not checked here

    # ---- L5
    def test_iced_and_position_read_through_the_one_policy_gate(self):
        """Work order 79 (was L5 of review 77: a provisional answer never opened them): iced and position read like every other kind check, through KnownStates with the
        default provisional='auto'; the policy of the device class decides (test_judge_79.OneGate). The user's answers open them on every class, as before."""
        seen = []
        real = known_states.KnownStates

        def spy(*args, **kwargs):
            seen.append(kwargs.get('provisional', 'auto'))
            return real(*args, **kwargs)
        with patch.object(known_states, 'KnownStates', spy):
            self.assertEqual(special_cells.iced_answered(self.review), (True, ''))
            self.assertEqual(special_cells.position_answered(self.review), (True, ''))
        self.assertEqual(seen, ['auto', 'auto'])

    # ---- L3
    def test_spin_one_does_not_reuse_the_move_name(self):
        text = (HERE / 'spin_one.py').read_text(encoding='utf-8')
        self.assertNotRegex(text, r'for cell, name in info')
        self.assertIn('check_position_cells', text)


class Documents(unittest.TestCase):
    def test_the_facts_are_in_the_game_docs_with_both_quotes(self):
        text = (ROOT / 'docs/game/rune-states.md').read_text(encoding='utf-8')
        for phrase in ('this look is 凍結 = your \'iced\' (can still dissolve); 冰封 is \'frozen\'', 'correct', 'the brackets mark those specified positions and are only information; the runes inside play normally',
                       '符石轉光', 'fz01.png', 'p01.png', 'usually wanted'):
            self.assertIn(phrase, text)

    def test_the_form_hints_say_it(self):
        hints = state_examples.STATE_HINTS
        self.assertIn('can still dissolve', hints['iced']); self.assertIn('CAN be dissolved', hints['iced']); self.assertIn('冰封', hints['iced']); self.assertIn('usually wanted', hints['iced'])
        self.assertIn('only information', hints['position']); self.assertIn('符石轉光', hints['position'])
        self.assertEqual(state_examples.STATE_TITLES['position'], 'Position bracket (指定位置)')
        self.assertIn('position', review_queue.STATES)
        self.assertEqual(set(hints), set(review_queue.STATES))
        self.assertTrue((ROOT / 'phone/tools/fixtures/review-states/position.png').is_file())

    def test_round_2_texts(self):
        states = (ROOT / '.agents/skills/tos-phone-tour/scripts/help/states.txt').read_text(encoding='utf-8')
        self.assertIn('The ONE exception is the state `iced`', states)
        doc = (ROOT / 'docs/game/rune-states.md').read_text(encoding='utf-8')
        for phrase in ('unclear_ice', 'ice_look_unclear', 'soft_masks', 'through the one policy gate', 'is a DARK rune'):
            self.assertIn(phrase, doc)
        self.assertNotIn('the label cannot be checked', doc)
        self.assertIn('the skill of the wave that names them', special_cells.POSITION_NOTE)
        self.assertIn('ice_look_unclear', (ROOT / '.agents/skills/tos-phone-tour/scripts/help/spin.txt').read_text(encoding='utf-8'))

    def test_the_marks_docstring_names_the_brackets(self):
        self.assertIn('POSITION', marks.__doc__); self.assertIn('p01.png', marks.__doc__)


class Recorder(unittest.TestCase):
    """phone/tools/record_answers_20261212.py: the two answers in a private store, with the quotes; then every gate reads them."""

    def test_the_two_answers_are_stored_once_and_read_by_the_gates(self):
        import record_answers_20261212 as record
        frames = Path(os.environ.get('TOS_TOUR2') or SHOTS / 'emulator/tour2')
        if not (frames / 'fz01.png').is_file():
            self.skipTest('emulator tour 2 frames not found (set TOS_TOUR2 or TOS_SHOTS)')
        # pane_answer keeps example crops in <temp folder>/ask-user-states-* (live behaviour, unchanged): here the temp folder is the test folder (work order 106)
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {'TOS_EVAL_SANDBOX': '1'}), patch.object(tempfile, 'gettempdir', return_value=tmp):
            review, data = Path(tmp) / 'review', Path(tmp) / 'data'
            import io
            out = io.StringIO()
            self.assertEqual(record.main(['--review', str(review), '--datasets', str(data), '--frames', str(frames)], out), 0)
            first = json.loads(out.getvalue())
            self.assertEqual([r['status'] for r in first], ['stored', 'stored'])
            self.assertEqual([(r['answer']['base'], r['answer']['states'], r['answer']['handling']) for r in first],
                             [('light', ['iced'], 'must clear'), ('dark', ['position'], ORDINARY)])
            self.assertIn('this look is 凍結 = your \'iced\' (can still dissolve)', first[0]['answer']['remarks'])
            self.assertIn('the brackets mark those specified positions and are only information', first[1]['answer']['remarks'])
            again = io.StringIO()
            self.assertEqual(record.main(['--review', str(review), '--datasets', str(data), '--frames', str(frames)], again), 0)
            self.assertEqual([r['status'] for r in json.loads(again.getvalue())], ['already stored', 'already stored'])
            rules = known_states.KnownStates(review)
            self.assertEqual(rules.kind_handling('iced'), ('must clear', ''))
            self.assertEqual(rules.kind_handling('position'), (ORDINARY, ''))
            self.assertEqual(special_cells.iced_answered(review), (True, ''))
            self.assertEqual(special_cells.position_answered(review), (True, ''))
            dry = io.StringIO()
            self.assertEqual(record.main(['--dry'], dry), 0)
            self.assertEqual([r['status'] for r in json.loads(dry.getvalue())], ['dry', 'dry'])


if __name__ == '__main__':
    unittest.main()
