"""Work order 89, item 4: the state `position` (yellow corner brackets) reaches the gate, and a position cell no longer flips the badge reading.

Replay-proven on the recorded frames (main folder phone/screenshots, read only; the tests that need them are skipped when they are not there):
  - the user's answer of 2026-12-12 (review sheet item 05cc12911ed6, dark:position, normal) is copied into phone/tools/fixtures/position-89 with the free-text question
    item of the same cell (fed37789ce34) that blocked it;
  - the gate replays of the two phone moves that the commander had to send by hand: 為歌姬獻上喝采 W1 m90 (gods-night/b/cd90b.ref.raw and the dim-phase gate capture)
    and 諸神的決裂 W9 bar 2 m44 (c44.ref.raw and its gate captures).
The gate replays read a store of their own, made of the fixture (issue #38): never the store of the user, and no provisional answer of a judge. The tests of this gate that need no recording
are in test_wo107_position.py (the brackets) and test_wo108_gate.py, test_wo108_marked_board.py (GO and END).
NOT proven here: a live move through the tool path (the moves above landed with the commander's exception rule; see the report of work order 89).
"""
import csv
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tempfile
import unittest

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / 'phone/tools'))
import known_states
import labelled
import marks
import review_queue as q
import special_cells

FIX = ROOT / 'phone/tools/fixtures/position-89'
ANSWER = '05cc12911ed6c5ed1827f39efcecf40ced26814e011e5bde097dd0c102cad859'
QUESTION = 'fed37789ce34fe6ceba997c6321b9b1bbfe198adde507d30dbe73e8284c2b4c7'


def main_shots():
    env = os.environ.get('TOS_SHOTS')
    found = [Path(env)] if env else [ROOT / 'phone/screenshots']
    done = sp.run(['git', '-C', str(ROOT), 'rev-parse', '--path-format=absolute', '--git-common-dir'], capture_output=True, text=True)
    if done.returncode == 0:
        found.append(Path(done.stdout.strip()).parent / 'phone' / 'screenshots')
    return next((c for c in found if (c / 'gods-night' / 'b').is_dir()), None)


SHOTS = main_shots()
P01 = SHOTS / 'emulator' / 'tour2' / 'p01.png' if SHOTS else None
B = SHOTS / 'gods-night' / 'b' if SHOTS else None


def raw_frame(path):
    return cv2.cvtColor(np.frombuffer(Path(path).read_bytes(), np.uint8).reshape(1170, 540, 3), cv2.COLOR_RGB2BGR)


def empty_store(root):
    """A review store without an answer in the folder ROOT."""
    review = Path(root) / 'review'
    (Path(root) / 'labelled').mkdir()
    for sub in ('items', 'questions'):
        (review / sub).mkdir(parents=True)
    return review


def fill_store(review, frame, answered_question=False):
    """The sheet with the question row (empty, or answered with free text) and the user's rune answer; items and the recognition summary of the answer. FRAME: the emulator frame P01.
    Returns the IDs of the answer and of the question. An item is named by the hash of its JSON, and the JSON holds the path of its frame: on the PC of the recordings the IDs are ANSWER and
    QUESTION, on another machine they are others."""
    ids = {}
    for key, meta in ((ANSWER, 'answer-item.json'), (QUESTION, 'question-item.json')):
        data = json.loads((FIX / meta).read_text(encoding='utf-8'))
        data['files'] = {'pre': str(frame)}
        text = json.dumps(data)
        ids[key] = sha256(text.encode('utf-8')).hexdigest()
        folder = review / 'items' / ids[key]
        folder.mkdir()
        (folder / 'item.json').write_text(text, encoding='utf-8')
        shutil.copy(FIX / 'crop.png', folder / 'crop.png')
    summary = (FIX / 'question-summary.md').read_text(encoding='utf-8').replace(ANSWER, ids[ANSWER])
    (review / 'questions' / f'question-{q.prompt_version(ids[ANSWER])[:24]}.md').write_text(summary, encoding='utf-8')   # a summary is named by the hash of its items
    with (FIX / 'labels.csv').open(encoding='utf-8', newline='') as handle:
        rows = [[ids.get(row[0], row[0]), *row[1:]] for row in csv.reader(handle)]
    head = rows[0]
    for row in rows[1:]:
        if row[0] == ids[ANSWER]:
            row[head.index('evidence')] = str(frame)
    if answered_question:
        for row in rows[1:]:
            if row[0] == ids[QUESTION]:
                row[head.index('answer')] = 'the brackets are information marks'
                row[head.index('who')] = 'user'
                row[head.index('time')] = '2026-12-12T16:00:00+00:00'
                row[head.index('source')] = 'user'
    with (review / 'labels.csv').open('w', encoding='utf-8', newline='') as handle:
        csv.writer(handle, lineterminator=chr(10)).writerows(rows)
    return ids[ANSWER], ids[QUESTION]


class Store(unittest.TestCase):
    """The review store of the real row, rebuilt in a temp folder."""
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.review = empty_store(self.root)

    def build(self, frame, answered_question=False):
        self.answer, self.question = fill_store(self.review, frame, answered_question)


@unittest.skipIf(P01 is None or not P01.is_file(), 'the emulator frame p01.png of 2026-12-12 is not on this machine')
class RealRow(Store):
    def test_the_real_row_reaches_the_gate_although_the_question_of_the_cell_is_open(self):
        self.build(P01)
        rules = known_states.KnownStates(self.review, provisional=None)
        self.assertEqual(rules.skipped, [])
        self.assertEqual(rules.kind_handling('position'), (q.ORDINARY, ''))   # before work order 89: (None, 'no user answer for the state position')

    def test_an_answered_free_text_question_of_the_cell_still_blocks(self):
        self.build(P01, answered_question=True)
        rules = known_states.KnownStates(self.review, provisional=None)
        self.assertEqual(rules.kind_handling('position')[0], None)   # the user said something that is not a rune label for these pixels: no rule from the cell

    def test_open_question_is_a_property_of_the_row(self):
        self.build(P01)
        index = q.QuestionIndex(self.review)
        sheet = q.sheet(self.review)
        meta, row = q.item(self.review, self.question), sheet[self.question]
        self.assertFalse(index.recognition(self.question, meta))
        self.assertTrue(index.open_question(self.question, meta, row))
        self.assertFalse(index.open_question(self.question, meta, dict(row, answer='x')))
        self.assertFalse(index.open_question(self.answer, q.item(self.review, self.answer), sheet[self.answer]))   # a rune question is not a free-text question

    def test_the_persist_path_no_longer_stops_on_the_open_question(self):
        """`labelled.persist` returned False without a word (current_rune_page: the peer item was an open free-text question): the labelled row was never written."""
        self.build(P01)
        line = q.sheet(self.review)[self.answer]
        questions = q.QuestionIndex(self.review)
        self.assertTrue(labelled.current_rune_page(self.review, line, q.item(self.review, self.answer), questions))

    def test_other_states_are_unchanged(self):
        self.build(P01)
        rules = known_states.KnownStates(self.review, provisional=None)
        self.assertEqual(rules.kind_handling('frozen')[0], None)   # no answer in this store: still none


class Synthetic(Store):
    """The same shape without the frame: a damaged question summary still blocks."""
    def test_a_damaged_summary_blocks(self):
        (self.review / 'questions' / 'question-0123456789abcdef01234567.md').write_text('# broken', encoding='utf-8')
        index = q.QuestionIndex(self.review)
        self.assertTrue(index.errors)


@unittest.skipIf(B is None or not (B / 'cd90b.ref.raw').is_file(), 'the recordings of 2026-12-15 (gods-night/b) are not on this machine')
class DimPhase(unittest.TestCase):
    def test_the_dim_end_of_the_pulse_is_still_a_bracket(self):
        """Top corners 0.82 to 0.92, bottom corners 0.14 to 0.48 (the m90 gate captures): the cells 0,4 and 5,4, and no neighbour."""
        for name in ('cd90b.ref.raw', 'drag-gate-1797320430116221200.raw', 'drag-gate-1797320399235565500.raw'):
            with self.subTest(name):
                self.assertEqual(marks.position_cells(raw_frame(B / name)), {(0, 4), (5, 4)})

    def test_no_other_frame_of_the_bounded_set_gets_a_bracket_from_the_dim_rule(self):
        """A bounded negative control (the sweep over all 1,696 saved frames was run once by the builder: two hits, both the dim frames of m90)."""
        names = sorted((SHOTS / 'arena-1214' / 'cmd').glob('*.ref.raw'))[:40]
        for path in names:
            frame = raw_frame(path)
            hsv = cv2.cvtColor(marks.board(frame), cv2.COLOR_BGR2HSV).astype(int)
            yellow = (hsv[..., 0] >= 22) & (hsv[..., 0] <= 38) & (hsv[..., 1] >= 170) & (hsv[..., 2] >= 120)
            last = 90 - marks.POSITION_INSET - marks.POSITION_PATCH
            for cell in marks.position_cells(frame):
                corners = sum(float(yellow[90 * cell[1] + oy:90 * cell[1] + oy + 12, 90 * cell[0] + ox:90 * cell[0] + ox + 12].mean()) >= marks.POSITION_SHARE
                              for oy in (2, last) for ox in (2, last))
                self.assertGreaterEqual(corners, 3, f'{path.name} {cell}: only the old rule may fire here')


@unittest.skipIf(B is None or not P01.is_file(), 'the recordings are not on this machine')
class GateReplay(unittest.TestCase):
    """The gate of work order 89 on the recorded captures of the two moves that the commander sent by hand."""
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.review = empty_store(tmp.name)
        fill_store(cls.review, P01)
        cls.old_data = os.environ.get('TOS_CELLS_DATA')
        os.environ['TOS_CELLS_DATA'] = str(SHOTS.parent / 'datasets' / 'cells')   # the classifier of the main folder (a builder worktree has none)
        cls.inspect = special_cells.inspect
        real = special_cells._REAL_INSPECT
        special_cells.inspect = lambda frame, timeout=120, detail=False: real(frame, timeout=max(timeout, 120), detail=detail)

    @classmethod
    def tearDownClass(cls):
        special_cells.inspect = cls.inspect
        if cls.old_data is None:
            os.environ.pop('TOS_CELLS_DATA', None)
        else:
            os.environ['TOS_CELLS_DATA'] = cls.old_data

    def gate(self, plan, ref, lives, base=None, plan_text=None):
        """(preflight result, [veto result of every live capture]); a result is 'ok' or the refusal text."""
        def run(call):
            try:
                call()
                return 'ok'
            except special_cells.Refused as refused:
                return str(refused)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'ref.raw'
            here = base or B
            path.write_bytes(cv2.cvtColor(raw_frame(here / ref), cv2.COLOR_BGR2RGB).tobytes())
            pre = special_cells.PreTouch(path, review=self.review, inspector=special_cells.inspect, badger=special_cells.badges_of, plan_text=plan_text if plan_text is not None else (here / plan).read_text(encoding='utf-8'))
            first = run(pre.preflight)
            return first, [run(lambda name=name: pre.veto(raw_frame(here / name))) for name in lives], pre

    def test_diva_w1_m90_dim_capture_passes_when_an_earlier_capture_read_the_badge(self):
        """Review 89 round 2 (H1): in the dim phase the badge of 0,4 is unsure (Badge?Water/Dark). The hue of marks.py must not judge it. Work order 93 (item 5, issue #8): the cell
        is judged over ALL captures of the gate: the reference read the badge of 0,4 with confidence (Water), the dim capture did not, no capture read another colour and the plan
        letter is Water: it passes (test_wo93_position.py replays the seven sends). Before: refused ('another mark' / 'no confident badge colour on this capture')."""
        first, lives, pre = self.gate('m90.plan', 'cd90b.ref.raw', ['drag-gate-1797320430116221200.raw'])
        self.assertEqual((first, lives), ('ok', ['ok']))
        self.assertTrue(any('read with confidence on the capture before the touch' in n for n in pre.notes))   # work order 107: the symbol reads the dim capture itself (93: an earlier capture)

    def test_run_2_w1_hidden_badge_phase_passes_the_right_plan_and_refuses_the_wrong_one(self):
        """Review 89 round 2 (H1): drag-gate-1797325089179714500.raw (m110): no badge reading at 0,4, the node reader says Water, marks.base_colour says Light. Before work order 89 the RIGHT
        plan (Water) was refused and a WRONG plan (Light) passed preflight and veto. Work order 93: both refused ('no confident badge colour in any capture'). Work order 107: the symbol
        in the middle of the rune reads Water (1.00) on this capture, so the right plan passes and the wrong one is refused by name."""
        frame = 'drag-gate-1797325089179714500.raw'
        text = (B / 'm110.plan').read_text(encoding='utf-8')
        rows = [line for line in text.splitlines() if line.startswith('[TOS] BOARD_ROW4=')]
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows[0].split('=')[1].startswith('Water,'))
        wrong = text.replace(rows[0], '[TOS] BOARD_ROW4=Light,' + rows[0].split('=')[1].split(',', 1)[1])
        first, lives, _ = self.gate('m110.plan', frame, [frame], plan_text=text)
        self.assertEqual((first, lives), ('ok', ['ok']))
        first, lives, _ = self.gate('m110.plan', frame, [frame], plan_text=wrong)
        self.assertIn('The plan has l at (0, 4) but the rune inside the position brackets is Water (symbol)', first)

    def test_a_dim_reference_no_longer_stops_the_reader(self):
        """Review 89 round 2 (M1): cd130.ref.raw (run 3): the node reader stopped on the REFERENCE, 0 badge cells (puzzle_outline_uncertain). Work order 93 (item 5): the reader sees both bracket
        cells now (phone/puzzle-outline.js: the dim rule of marks.py), so nothing stops it and the gate judges the cells over the captures."""
        first, lives, _ = self.gate('m130.plan', 'cd130.ref.raw', ['drag-gate-1797320399235565500.raw'])
        self.assertNotIn('The cell reader stopped', first)
        self.assertNotIn('The cell reader stopped', lives[0])
        self.assertEqual((first, lives), ('ok', ['ok']))

    def test_diva_w1_m90_dimmest_phase_is_read_now(self):
        """Opened by work order 93 (item 5): at the dimmest phase the node reader used to stop (ABORT=puzzle_outline_uncertain, no cell read). It reads the board now (the brackets own their
        glow lines); the cell 0,4 is judged by the captures of the gate."""
        first, lives, pre = self.gate('m90.plan', 'cd90b.ref.raw', ['drag-gate-1797320399235565500.raw'])
        self.assertEqual((first, lives), ('ok', ['ok']))

    def test_gods_w9_m44_position_cells_with_a_confident_badge(self):
        first, lives, pre = self.gate('m44.plan', 'c44.ref.raw', ['drag-gate-1797283579024756200.raw', 'drag-gate-1797283619253754400.raw'])
        self.assertEqual((first, lives), ('ok', ['ok', 'ok']))   # before: the hue of marks.py read Water as Light at 5,0: 'The plan has w at (5, 0) but the rune under the mark is Light'
        self.assertTrue(any('position brackets at 5,0 5,3' in n for n in pre.notes))

    def test_a_wrong_plan_colour_on_a_position_cell_is_still_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan = Path(tmp) / 'bad.plan'
            text = (B / 'm44.plan').read_text(encoding='utf-8')
            rows = [line for line in text.splitlines() if line.startswith('[TOS] BOARD_ROW')]
            self.assertEqual(len(rows), 5)
            plan.write_text(text.replace(rows[0], rows[0].rsplit(',', 1)[0] + ',Fire'), encoding='utf-8')
            shutil.copy(B / 'c44.ref.raw', Path(tmp) / 'c44.ref.raw')
            first, lives, pre = self.gate('bad.plan', 'c44.ref.raw', [], base=Path(tmp))
        self.assertIn('The plan has', first)
        self.assertIn('5, 0', first)


if __name__ == '__main__':
    unittest.main()
