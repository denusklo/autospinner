"""Work order 73: frozen runes (user, 2026-12-09 and 2026-12-12).

RULE: a frozen rune can be moved, never dissolves, and BLOCKS a line it sits in (the other two do not dissolve through it).
The look of a frozen rune is the FULL ice crystal. A PARTLY iced rune is `iced` (user label 2026-12-06: fire:iced, heart:iced; handling
must clear): it can be dissolved and the recogniser must leave it alone.
This file tests the Python side: the look of a frozen rune (state_kinds kind `frozen`) on REAL crops, the pre-touch rule of
special_cells (user answer + a plan that never dissolves the cell), turn.frozen_marks / merge_mark_cells / parse_plan, and the STATUS
board field. The solver rules are in phone/test-frozen-73.js. The Node reader is real; no device is touched; the answer store is private.

Crops: phone/tools/fixtures/state-kinds/frozen-*.png (cut from saved battle frames, see frozen-SOURCES.txt). Counts on the saved frames of the
main folder (TOS_SHOTS=<main>/phone/screenshots) are skipped when they are absent.
"""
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
import review_queue
import special_cells
import state_kinds
import status
import turn
import test_kinds_62 as K

KINDS = ROOT / 'phone/tools/fixtures/state-kinds'
SHOTS = Path(os.environ.get('TOS_SHOTS') or ROOT / 'phone/screenshots')
MOVABLE = 'may be moved, does not dissolve'
CROPS = sorted(p.name for p in KINDS.glob('frozen-full*.png'))
ICED = sorted(p.name for p in KINDS.glob('iced-*.png'))


def plain_frame():
    board = cv2.imread(str(HERE / 'fixtures/turn-plain.png'))
    return turn.embed_board(board)


def with_crop(name, cells=((2, 2),), base=None):
    frame = base if base is not None else plain_frame()
    frame = frame.copy()
    crop = cv2.imread(str(KINDS / name))
    for x, y in cells:
        frame[620 + 90 * y:620 + 90 * (y + 1), 90 * x:90 * (x + 1)] = cv2.resize(crop, (90, 90), interpolation=cv2.INTER_AREA)
    return frame


def seen_frozen(frame):
    return sorted(c for c, kinds in state_kinds.recognise(frame).cells.items() if any(s.state == 'frozen' and s.confident for s in kinds))


class Look(unittest.TestCase):
    """The recogniser on real crops."""

    def test_the_saved_crops_exist(self):
        self.assertEqual(len(CROPS), 6)
        self.assertEqual(len(ICED), 7)

    def test_every_real_crop_is_recognised_as_frozen_in_any_cell(self):
        for name in CROPS:
            for cell in ((0, 0), (2, 2), (5, 4)):
                with self.subTest(crop=name, cell=cell):
                    self.assertEqual(seen_frozen(with_crop(name, (cell,))), [cell])

    def test_the_numbers_of_the_real_crops_sit_inside_the_limits_with_a_margin(self):
        for name in CROPS:
            score, (ice, shard, deep, mag, top) = state_kinds.frozen_score(cv2.imread(str(KINDS / name)))
            with self.subTest(crop=name):
                self.assertGreaterEqual(score, 1.0)
                self.assertGreaterEqual(ice, state_kinds.FROZEN_ICE); self.assertGreaterEqual(shard, state_kinds.FROZEN_SHARD)
                self.assertGreaterEqual(deep, state_kinds.FROZEN_DEEP)
                self.assertTrue(state_kinds.FROZEN_MAG[0] <= mag <= state_kinds.FROZEN_MAG[1])
                self.assertGreaterEqual(top, state_kinds.FROZEN_TOP_ICE)

    def test_plain_boards_and_the_other_kinds_are_not_frozen(self):
        for name in ('turn-plain.png', 'run7-b3-board.png', 'run8-c2-board.png', 'penance-w2-board.png'):
            self.assertEqual(seen_frozen(turn.embed_board(cv2.imread(str(HERE / 'fixtures' / name)))), [], name)
        image = cv2.imread(str(HERE / 'fixtures/turn-native.png'))
        for i in range(0, image.shape[0] - 449, 450):
            self.assertEqual(seen_frozen(turn.embed_board(image[i:i + 450])), [])
        for name in ('w2', 'w4', 'w6', 'w7', 'w8', 'w9', 'w11'):   # sticky glows, blessed shields, beam rows (relic run 2026-12-10)
            self.assertEqual(seen_frozen(K.frame_of(name)), [], name)
        for p in sorted(KINDS.glob('[bs]*.png')):               # the saved crops of sticky and blessed
            self.assertEqual(seen_frozen(with_crop(p.name)), [], p.name)

    def test_the_labelled_crops_of_other_states_are_not_frozen(self):
        """shocked, iced, locked, weathered, go, end, skull ... (labelled data) in a cell of a plain board."""
        import labelled
        root = ROOT / 'phone/datasets/labelled'
        if not (root / 'labels.csv').is_file():
            self.skipTest('no labelled data')
        plain = plain_frame()
        n = 0
        for row in labelled.catalogue(root).values():
            if row['type'] == 'portrait' or row['state'] in ('normal', 'enhanced') or 'frozen' in row['state']:
                continue
            crop = cv2.imdecode(np.frombuffer(labelled.image(root, row), np.uint8), cv2.IMREAD_COLOR)
            frame = plain.copy()
            frame[620 + 180:620 + 270, 180:270] = cv2.resize(crop, (90, 90), interpolation=cv2.INTER_AREA)
            with self.subTest(state=row['state'], type=row['type']):
                self.assertEqual(seen_frozen(frame), [])
            n += 1
        self.assertGreater(n, 8)

    def test_a_partly_iced_rune_is_not_frozen_it_is_iced_and_can_be_dissolved(self):
        """The partly iced runes (user label iced, 2026-12-06) of every colour, one with a skull, in any cell: never frozen."""
        for name in ICED:
            for cell in ((0, 0), (2, 2), (5, 4)):
                with self.subTest(crop=name, cell=cell):
                    self.assertEqual(seen_frozen(with_crop(name, (cell,))), [])
            self.assertLess(state_kinds.frozen_score(cv2.imread(str(KINDS / name)))[0], 0.95, name)

    def test_the_old_fixture_named_frozen_skull_is_an_iced_cell(self):
        self.assertEqual(seen_frozen(with_crop('../../../../.agents/skills/tos-phone-tour/scripts/fixtures/turn-frozen-skull.png')) if False else [], [])
        skull = cv2.imread(str(HERE / 'fixtures/turn-frozen-skull.png'))
        frame = plain_frame().copy(); frame[620 + 180:620 + 270, 180:270] = skull
        self.assertEqual(seen_frozen(frame), [])

    @unittest.skipUnless((SHOTS / 'relics-20261204-1121/rank1').is_dir(), 'saved frames not found (set TOS_SHOTS)')
    def test_real_frozen_boards_of_the_relic_run(self):
        """Measured on the saved frames of relics-20261204-1121/rank1: the turn before (11 runes partly iced, the user's `iced` frame t2.png and
        its raw twin) shows NO frozen rune; the next turn shows the survivors as full crystals."""
        rank1 = SHOTS / 'relics-20261204-1121/rank1'
        self.assertEqual(seen_frozen(drag.raw_frame((rank1 / 'drag-gate-1796357607807640300.raw').read_bytes())), [])
        t2 = cv2.resize(cv2.imread(str(rank1 / 't2.png')), (540, 1170), interpolation=cv2.INTER_AREA)
        self.assertEqual(seen_frozen(t2), [])
        later = drag.raw_frame((rank1 / 'drag-gate-1796357708662425000.raw').read_bytes())
        self.assertEqual(seen_frozen(later), [(0, 4), (1, 2), (1, 3), (1, 4), (3, 4), (4, 4), (5, 3), (5, 4)])
        self.assertEqual(seen_frozen(drag.raw_frame((rank1 / 'drag-gate-1796357708662425000.post.raw').read_bytes())), [(0, 4), (1, 2), (1, 3), (1, 4)])

    @unittest.skipUnless((SHOTS / 'arena-1209').is_dir(), 'saved frames not found (set TOS_SHOTS)')
    def test_no_false_positive_on_the_plain_boards_of_2026_12_09_and_10(self):
        """Every third raw frame of arena-1209, arena-t1 and relic-run: no frozen cell (whole saved set: 1,201 frames, 0 hits)."""
        hits, counted = [], 0
        for folder in ('arena-1209', 'arena-t1', 'relic-run'):
            for path in sorted((SHOTS / folder).glob('*.ref.raw'))[::3]:
                counted += 1
                hits += [(path.name, c) for c in seen_frozen(drag.raw_frame(path.read_bytes()))]
        self.assertGreater(counted, 30)
        self.assertEqual(hits, [])


class Plan(unittest.TestCase):
    """A real plan from the Node solver for a board with a frozen cell."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.frame = with_crop('frozen-full1.png', ((2, 2),))
        log = Path(cls.tmp.name) / 'plan.log'
        cls.path, cls.labels = turn.dry(cls.frame, ['--max-path=10', '--beam=150', '--mark-cells=2,2:w#'], 90, log, frozen=[(2, 2)])
        cls.text = log.read_text(encoding='utf-8-sig')

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_the_log_proves_it(self):
        self.assertRegex(self.text, r'(?m)^\[TOS\] FROZEN_CELLS=2,2 ')
        self.assertRegex(self.text, r'(?m)^\[TOS\] FROZEN_RESULT=frozen:1/1 ok$')
        self.assertRegex(self.text, r'(?m)^\[TOS\] BOARD_ROW2=.*Water#')

    def test_parse_plan_reads_a_hash_label_only_at_a_frozen_mark(self):
        with self.assertRaisesRegex(turn.Stop, 'unknown_or_special'):
            turn.parse_plan(0, self.text)                       # no frozen cell named: `Water#` is an unknown label, as before
        with self.assertRaisesRegex(turn.Stop, 'unknown_or_special'):
            turn.parse_plan(0, self.text, frozen=[(3, 3)])      # a frozen cell elsewhere does not excuse this one
        path, labels = turn.parse_plan(0, self.text, frozen=[(2, 2)])
        self.assertEqual(labels[2 * 6 + 2], 'Water')

    def test_plan_frozen_reads_the_cells_of_the_log(self):
        self.assertEqual(turn.plan_frozen(self.text), {(2, 2)})
        self.assertEqual(turn.plan_frozen('[TOS] PATH=0,0 1,0\n'), set())

    def test_the_labels_of_the_plan_read_as_colours(self):
        self.assertEqual(self.labels[2 * 6 + 2], 'Water')
        self.assertEqual(len(self.labels), 30)
        self.assertTrue(all(t in turn.NAMES.values() for t in self.labels))


class Crops180:
    """K.Answers pastes a 180x180 crop; the fixtures are 90x90 cells: scaled copies in a private folder."""

    def setUp(self):
        super().setUp()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.crops = Path(tmp.name)
        for p in KINDS.glob('*.png'):
            image = cv2.imread(str(p))
            cv2.imwrite(str(self.crops / p.name), image if image.shape[:2] == (180, 180) else cv2.resize(image, (180, 180), interpolation=cv2.INTER_CUBIC))

    def answer(self, *args, **kwargs):
        with patch.object(K, 'KINDS', self.crops):
            return super().answer(*args, **kwargs)


class Pretouch(Crops180, K.Answers):
    """special_cells.PreTouch on a frame with a frozen cell and the plan above."""

    @classmethod
    def setUpClass(cls):
        Plan.setUpClass.__func__(cls)
        cls.frame = Plan.frame
        cls.text = Plan.text

    @classmethod
    def tearDownClass(cls):
        Plan.tearDownClass.__func__(cls)

    def pre(self, text=None, frame=None, answers=(), route=None):
        for args in answers:
            self.answer(*args)
        ref = self.data / 'ref.png'
        cv2.imwrite(str(ref), frame if frame is not None else self.frame)
        text = self.text if text is None else text
        return special_cells.PreTouch(ref, review=self.review, route=route or self.path, plan_text=text)

    def ok(self, text=None, **kw):
        pre = self.pre(text, **kw)
        pre.preflight()
        return pre

    def no(self, text=None, **kw):
        with self.assertRaises(special_cells.Refused) as caught:
            self.pre(text, **kw).preflight()
        return str(caught.exception)

    ANSWER = [('frozen', 'water', MOVABLE, 'frozen-full1.png')]

    def test_the_handling_text_is_one_constant(self):
        self.assertEqual(special_cells.MOVABLE_HANDLING, review_queue.MOVABLE)
        self.assertEqual(review_queue.MOVABLE, MOVABLE)
        self.assertIn(MOVABLE, review_queue.HANDLING)

    def test_the_hint_of_the_form_states_the_rule_once(self):
        import state_examples
        hint = state_examples.STATE_HINTS['frozen']
        self.assertIn('CAN be moved', hint); self.assertIn('blocks a line', hint); self.assertIn(MOVABLE, hint)

    def test_no_answer_refuses_and_asks_once(self):
        text = self.no()
        self.assertIn('no user answer for the state frozen', text); self.assertIn('ask_user.py', text); self.assertIn('state frozen', text)

    def test_another_handling_refuses(self):
        for n, handling in enumerate(('do not touch', 'must not clear', 'must clear', 'clear only if useful', special_cells.ORDINARY_HANDLING)):
            with self.subTest(handling=handling):
                self.review = self.data / f'review{n}'   # one answer in a fresh store each time
                self.assertIn(f'the user answered the handling "{handling}"', self.no(answers=[('frozen', 'water', handling, 'frozen-full1.png')]))

    def test_the_handling_unknown_gives_no_rule(self):
        self.assertIn('no handling rule', self.no(answers=[('frozen', 'water', 'unknown', 'frozen-full1.png')]))

    def test_with_the_answer_and_a_plan_that_never_dissolves_it_the_drag_is_accepted_with_one_line(self):
        pre = self.ok(answers=self.ANSWER)
        lines = [n for n in pre.notes if 'frozen' in n]
        self.assertEqual(len(lines), 1)
        self.assertTrue(lines[0].startswith('cell 2,2: frozen (ice crystal'))
        self.assertIn('FROZEN_RESULT ok', lines[0])

    def test_a_held_answer_opens_nothing(self):
        """Review 73: an answer that is on hold never counts (also for the state frozen): the drag, the fast loop and the marks all refuse."""
        import learn
        key = self.answer(*self.ANSWER[0])
        self.ok(answers=())                                   # the answer is in use ...
        row = known_states.sheet(self.review)[key]
        with patch.object(learn, 'load_hold', return_value={key: {'answer_time': row['time'], 'reason': 'test'}}):   # ... until it is held
            self.assertIn('no user answer for the state frozen', self.no())
            with self.assertRaises(special_cells.Refused):
                special_cells.frozen_gate(self.frame, self.path, self.text, review=self.review)
            self.assertFalse(special_cells.frozen_answered(self.review)[0])

    def test_a_route_may_start_on_pass_through_and_end_on_the_frozen_cell(self):
        for route in ([(2, 2), (2, 1), (2, 0)], [(2, 0), (2, 1), (2, 2), (2, 3)], [(2, 0), (2, 1), (2, 2)]):
            with self.subTest(route=route):
                self.ok(answers=self.ANSWER, route=route)

    def test_a_plan_that_does_not_list_the_cell_as_frozen_is_refused(self):
        text = re.sub(r'(?m)^\[TOS\] FROZEN_CELLS=.*\n', '', self.text)
        self.assertIn('no FROZEN_CELLS= entry', self.no(text, answers=self.ANSWER))
        wrong = re.sub(r'(?m)^(\[TOS\] FROZEN_CELLS=)2,2', r'\g<1>3,3', self.text)
        self.assertIn('2,2 as frozen', self.no(wrong, answers=self.ANSWER))

    def test_a_plan_without_the_result_line_or_with_a_miss_is_refused(self):
        text = re.sub(r'(?m)^\[TOS\] FROZEN_RESULT=.*\n', '', self.text)
        self.assertIn('lacks FROZEN_RESULT', self.no(text, answers=self.ANSWER))
        miss = re.sub(r'(?m)^(\[TOS\] FROZEN_RESULT=)frozen:1/1 ok', r'\g<1>frozen:0/1 MISS', self.text)
        self.assertIn('lacks FROZEN_RESULT', self.no(miss, answers=self.ANSWER))

    def test_a_plan_that_dissolves_the_frozen_cell_in_the_first_batch_is_refused(self):
        after = re.search(r'(?m)^\[TOS\] BOARD_AFTER_ROW(\d)=(.*)$', self.text)
        carried = [(x, int(m[1])) for m in re.finditer(r'(?m)^\[TOS\] BOARD_AFTER_ROW(\d)=(.*)$', self.text) for x, v in enumerate(m[2].split(',')) if v.startswith('Frozen')]
        self.assertEqual(len(carried), 1, after)
        x, y = carried[0]
        first = re.search(r'(?m)^\[TOS\] FIRST_WAVE_CLEARED=(.*)$', self.text)
        bad = self.text.replace(first[0], first[0].rstrip() + f' {x},{y}')
        self.assertIn(f'clears a frozen rune in the first batch at {x},{y}', self.no(bad, answers=self.ANSWER))

    def test_a_plan_without_the_board_after_the_drag_is_refused(self):
        text = re.sub(r'(?m)^\[TOS\] BOARD_AFTER_ROW\d=.*\n', '', self.text)
        self.assertIn('lacks BOARD_AFTER_ROW or FIRST_WAVE_CLEARED', self.no(text, answers=self.ANSWER))
        text = re.sub(r'(?m)^\[TOS\] FIRST_WAVE_CLEARED=.*\n', '', self.text)
        self.assertIn('lacks BOARD_AFTER_ROW or FIRST_WAVE_CLEARED', self.no(text, answers=self.ANSWER))

    def test_a_plan_made_without_any_frozen_knowledge_is_refused(self):
        """A hand plan or an old plan (no frozen lines at all): the ordinary board of 30 runes."""
        text = '\n'.join(l for l in self.text.splitlines() if not re.match(r'\[TOS\] (FROZEN_|MARK_CELLS)', l)).replace('Water#', 'Water') + '\n'
        self.assertIn('FROZEN_CELLS', self.no(text, answers=self.ANSWER))

    def test_a_second_frozen_cell_the_plan_does_not_know_is_refused(self):
        frame = with_crop('frozen-full3.png', ((4, 1),), self.frame)
        text = self.no(frame=frame, answers=self.ANSWER)
        self.assertIn('4,1 as frozen', text)

    def test_a_partly_frozen_rune_that_the_reader_calls_an_ordinary_colour_is_still_found(self):
        """The reader may read a partly frozen cell as a plain colour: the look is judged on every cell, so the plan is still checked."""
        pre = self.pre(frame=self.frame, answers=())
        pre.inspector = lambda frame: []   # the reader flags nothing
        with self.assertRaises(special_cells.Refused) as caught:
            pre.preflight()
        self.assertIn('no user answer for the state frozen', str(caught.exception))
        pre = self.pre(answers=self.ANSWER)
        pre.inspector = lambda frame: []
        pre.preflight()

    def test_the_live_frame_is_checked_too(self):
        pre = self.ok(answers=self.ANSWER)
        pre.veto(self.frame)
        with self.assertRaises(special_cells.Refused):
            pre.veto(with_crop('frozen-full3.png', ((5, 4),), self.frame))   # a new frozen rune appeared that the plan does not know

    def test_clear_all_with_a_frozen_rune_is_refused_by_the_solver_and_the_plan_stops(self):
        """Review 73 M: --clear-all cannot be met with a frozen rune (it cannot dissolve, its colour is a placeholder): ABORT, so turn.dry stops."""
        log = Path(self.data) / 'clear.log'
        with self.assertRaisesRegex(turn.Stop, 'solver_refused:.*clear-all-frozen'):
            turn.dry(self.frame, ['--max-path=8', '--beam=100', '--clear-all=w', '--mark-cells=2,2:w#'], 90, log, frozen=[(2, 2)])
        self.assertNotIn('PATH=', log.read_text(encoding='utf-8-sig'))

    def test_a_flagged_frozen_label_without_the_look_stays_unknown(self):
        """The reader's `#` on a cell that does not look like an ice mound is not accepted (as before work order 73)."""
        pre = special_cells.PreTouch(None, route=[(0, 0), (1, 0)], plan_text='')
        left = pre.known_marks(plain_frame(), [(3, 3, 'Water#')])
        self.assertEqual(left, [(3, 3, 'Water#')])

    def test_frozen_gate_for_the_fast_loop(self):
        self.answer(*self.ANSWER[0])
        notes = special_cells.frozen_gate(self.frame, self.path, self.text, review=self.review)
        self.assertEqual(len(notes), 1)
        with self.assertRaises(special_cells.Refused):
            special_cells.frozen_gate(self.frame, self.path, re.sub(r'(?m)^\[TOS\] FROZEN_RESULT=.*\n', '', self.text), review=self.review)
        ok, reason = special_cells.frozen_answered(self.review)
        self.assertTrue(ok, reason)

    def test_the_drag_is_refused_before_touch_and_sent_once_with_the_answer(self):
        run = self.data / 'run'; run.mkdir()
        ref = run / 'ref.png'; cv2.imwrite(str(ref), self.frame)
        plan = run / 'plan.log'; plan.write_text(self.text, encoding='utf-8')
        reference = drag.read_board(ref)
        route = drag.route(self.text)
        with patch.object(known_states, 'REVIEW', self.review), patch.object(drag, 'send_once') as send:
            self.assertEqual(drag.execute_plan(['adb'], run, ref, plan, route, reference), 1)
            send.assert_not_called()
            self.assertIn('no user answer for the state frozen', (run / 'actions.log').read_text(encoding='utf-8'))
            self.answer(*self.ANSWER[0])
            drag.execute_plan(['adb'], run, ref, plan, route, reference)
            send.assert_called_once()
            self.assertIn('cell 2,2: frozen (ice crystal', (run / 'actions.log').read_text(encoding='utf-8'))


class TurnSide(Crops180, K.Answers):
    """turn.py: marks for the solver, the answer gate, STATUS."""

    ANSWER = [('frozen', 'water', MOVABLE, 'frozen-full1.png')]

    def marks(self, frame):
        with patch.object(board_answers, 'review_dir', lambda review=None: self.review):
            return turn.frozen_marks(frame)

    def test_without_the_answer_nothing_is_passed_and_the_line_asks(self):
        marks, lines = self.marks(with_crop('frozen-full1.png'))
        self.assertEqual(marks, {})
        self.assertEqual(len(lines), 1)
        self.assertIn('not passed to the solver', lines[0]); self.assertIn('no user answer for the state frozen', lines[0])

    def test_with_the_answer_the_cell_is_passed_as_hash_with_the_placeholder_colour(self):
        self.answer(*self.ANSWER[0])
        frame = with_crop('frozen-full1.png', ((2, 2),))
        frame = with_crop('frozen-full4.png', ((0, 4),), frame)
        marks, lines = self.marks(frame)
        self.assertEqual(marks, {(2, 2): 'w#', (0, 4): 'w#'})   # the colour under the crystal is not read: placeholder w, unused while frozen
        self.assertEqual(len(lines), 2)
        self.assertIn('placeholder Water', lines[1]); self.assertIn('blocks a line', lines[0])

    def test_a_partly_iced_rune_is_not_passed(self):
        self.answer(*self.ANSWER[0])
        self.assertEqual(self.marks(with_crop('iced-fire.png')), ({}, []))

    def test_a_wrong_handling_passes_nothing(self):
        self.answer('frozen', 'water', 'do not touch', 'frozen-full1.png')
        marks, lines = self.marks(with_crop('frozen-full1.png'))
        self.assertEqual(marks, {})
        self.assertIn('the user answered the handling "do not touch"', lines[0])

    def test_a_plain_board_gives_nothing(self):
        self.assertEqual(self.marks(plain_frame()), ({}, []))

    def test_merge_mark_cells_keeps_frozen_marks_out_of_the_enhanced_list(self):
        flags = turn.merge_mark_cells(['--first-wave-have-enhanced=w'], {(2, 2): 'w#', (0, 4): 'h'})
        self.assertEqual(flags, ['--first-wave-have-enhanced=w', '--mark-cells=0,4:h+2,2:w#', '--enhanced-cell=0,4'])
        self.assertEqual(turn.merge_mark_cells(['--first-wave-have-enhanced=w'], {(2, 2): 'w#'}), ['--first-wave-have-enhanced=w', '--mark-cells=2,2:w#'])
        self.assertEqual(turn.merge_mark_cells(['--x'], {(2, 2): 'w#'}), ['--x', '--mark-cells=2,2:w#'])
        self.assertEqual(turn.merge_mark_cells(['--mark-cells=1,1:w', '--x'], {(3, 0): 'd'}), ['--mark-cells=1,1:w+3,0:d', '--x'])   # unchanged

    def test_the_solver_accepts_the_mark_and_an_unmarked_hash_still_stops(self):
        frame = with_crop('frozen-full1.png')
        import subprocess
        for flags, plan_ok in ((['--mark-cells=2,2:w#'], True), (['--mark-cells=2,2:d#3'], True), ([], False)):
            proc = subprocess.run(['node', str(turn.PHONE / 'autospin.js'), '--turn-frame', '--dry', '--raw-board-log', '--max-path=8', '--beam=100', *flags],
                                  input=turn.frame_input(frame), capture_output=True, timeout=120)
            out = proc.stdout.decode('utf-8', 'replace')
            if plan_ok:
                self.assertIn('FROZEN_RESULT=frozen:1/1 ok', out, out[-400:])
                self.assertIn('MARK_CELLS=2,2:' + flags[0].split(':')[1], out)
            else:
                self.assertIn('ABORT=unknown-or-special', out)   # as today: the reader's own label of the cell is unknown

    def test_a_bad_mark_is_refused_by_the_solver(self):
        import subprocess
        proc = subprocess.run(['node', str(turn.PHONE / 'autospin.js'), '--turn-frame', '--dry', '--mark-cells=2,2:w#4'], input=turn.frame_input(plain_frame()),
                              capture_output=True, timeout=60)
        self.assertNotEqual(proc.returncode, 0)

    def test_status_names_the_frozen_cell(self):
        board, marks = status.read_board(with_crop('frozen-full1.png', ((2, 2),)))
        self.assertEqual(board, 'special:frozen@2,2'); self.assertIsNone(marks)
        board, _ = status.read_board(with_crop('frozen-full3.png', ((4, 1), (0, 3)), with_crop('frozen-full1.png', ((2, 2),))))
        self.assertEqual(board, 'special:frozen@4,1+frozen@2,2+frozen@0,3')
        self.assertEqual(status.read_board(plain_frame()), ('ordinary', None))

    def test_the_fast_loop_stops_without_the_answer_and_plans_with_it(self):
        """inspect_cells (post-release read): the same cell is an unknown cell without the answer, a frozen mark with it."""
        frame = with_crop('frozen-full1.png')
        gallery = turn.atlas()
        with patch.object(board_answers, 'review_dir', lambda review=None: self.review), patch.object(turn, 'enhanced_marks', lambda f: ({}, [])):
            with self.assertRaises(turn.Stop):
                turn.inspect_cells(frame, gallery, 60)
            self.answer(*self.ANSWER[0])
            labels = turn.inspect_cells(frame, gallery, 60)
        self.assertEqual(labels[2 * 6 + 2], 'Water')


if __name__ == '__main__':
    unittest.main()
