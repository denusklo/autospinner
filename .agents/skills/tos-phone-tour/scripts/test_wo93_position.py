"""Work order 93, item 5 (issue #8): the yellow position brackets on 地獄級 W1 pass the gate over the captures of the gate, without the commander's allowance.

Replay-proven on the recorded frames of the main folder (gods-night/b, read only; skipped when they are not there): the seven sends m90, m110, m130, m150, m170, m190, m210 of
2026-12-15 and 2026-12-16 (the same board every time: columns Water Water Heart Heart Heart Dark after 士道's cast, eye badges on columns 0, 1 and 5, brackets at 0,4 and 5,4). Each
send is replayed with its reference capture (cdN.ref.raw) and every live gate capture that the run kept (drag-gate-*.raw, named in actions.log).
Result: five of the seven pass (m90, m110, m130, m190, m210); m150 (4 captures) and m170 (3 captures) do NOT: in no capture of them the badge colour of 0,4 is read with confidence
(the reader: `Badge?Water/Dark`), so the rule 'at least one capture reads it with confidence' cannot pass them. They still need a fresh capture (the pulse changes it) or the hand-off.
NOT proven here: a live move through the tool path (all seven landed under the commander's allowance).
"""
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
import unittest
from collections import namedtuple

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import marks
import replay93
import special_cells

SHOTS = replay93.SHOTS
B = SHOTS / 'gods-night' / 'b' if SHOTS else None
REVIEW = replay93.REVIEW
HAVE = B is not None and (B / 'cd90.ref.raw').is_file() and REVIEW is not None and (REVIEW / 'labels.csv').is_file()


def lives_of(ref, plan):
    out = []
    for line in (B / 'actions.log').read_text(encoding='utf-8', errors='replace').splitlines():
        m = re.match(r'\S+ \| (drag-gate-\d+\.raw) \| ' + re.escape(ref) + r' \| ' + re.escape(plan) + r' \|', line)
        if m and (B / m[1]).is_file():
            out.append(m[1])
    return out


@unittest.skipUnless(HAVE, 'the recordings of 2026-12-15 and 2026-12-16 or the review store are not on this machine')
class W1Replay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old_data, cls.old_inspect = os.environ.get('TOS_CELLS_DATA'), special_cells.inspect
        replay93.use_main_classifier()

    @classmethod
    def tearDownClass(cls):
        special_cells.inspect = cls.old_inspect
        if cls.old_data is None:
            os.environ.pop('TOS_CELLS_DATA', None)
        else:
            os.environ['TOS_CELLS_DATA'] = cls.old_data

    def replay(self, move, plan_text=None):
        ref, plan = f'cd{move[1:]}.ref.raw', f'{move}.plan'
        lives = lives_of(ref, plan)
        if plan_text is None:
            return replay93.gate('gods-night/b', move, ref, lives)
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp) / 'run'
            run.mkdir()
            shutil.copy(B / ref, run / ref)
            for name in lives:
                shutil.copy(B / name, run / name)
            (run / plan).write_text(plan_text, encoding='utf-8')
            old, replay93.SHOTS = replay93.SHOTS, Path(tmp)
            try:
                return replay93.gate('run', move, ref, lives)
            finally:
                replay93.SHOTS = old

    def test_five_of_the_seven_sends_pass_over_their_captures(self):
        """Before: m90 live 'ABORT=puzzle_outline_uncertain ... no cell was read', m110 live 'no confident badge colour on this capture', m130 'puzzle_outline_uncertain' on the reference, m190 and m210 on the reference 'carries another mark (Dark+)'."""
        for move in ('m90', 'm110', 'm130', 'm190', 'm210'):
            with self.subTest(move):
                first, lives, pre = self.replay(move)
                self.assertEqual((first, set(lives)), ('ok', {'ok'}), (first, lives))
                self.assertGreaterEqual(len(lives), 1)

    def test_m150_and_m170_stay_refused_no_capture_reads_the_cell_with_confidence(self):
        for move in ('m150', 'm170'):
            with self.subTest(move):
                first, lives, _ = self.replay(move)
                self.assertEqual(first, 'ok')   # the preflight leaves the cell pending
                self.assertTrue(lives)
                for text in lives:
                    self.assertIn('no confident badge colour in any capture of this gate', text)

    def test_a_wrong_plan_letter_at_a_bracket_cell_is_refused_on_every_capture(self):
        for move in ('m90', 'm130'):
            with self.subTest(move):
                plan = (B / f'{move}.plan').read_text(encoding='utf-8', errors='replace')
                row = re.search(r'^\[TOS\] BOARD_ROW4=(.*)$', plan, re.M)
                cells = row[1].split(',')
                self.assertEqual(cells[0], 'Water')
                cells[0] = 'Fire'
                wrong = plan.replace(row[0], '[TOS] BOARD_ROW4=' + ','.join(cells))
                first, lives, _ = self.replay(move, wrong)
                self.assertTrue('Fire' in first or 'plan has f' in first or any('The plan has f' in t for t in lives), (first, lives))
                self.assertNotEqual((first, set(lives)), ('ok', {'ok'}))

    def test_the_dim_phase_is_no_puzzle_outline_on_the_reader(self):
        """The node reader (phone/autospin.js --inspect-cells) on the dim live capture of m90: both bracket cells, no ABORT=puzzle_outline_uncertain."""
        import cv2
        import subprocess as sp
        frame = replay93.frame_of(B / lives_of('cd90.ref.raw', 'm90.plan')[0])
        image = cv2.resize(frame, (1080, 2340), interpolation=cv2.INTER_NEAREST)
        done = sp.run(['node', str(special_cells.PHONE / 'autospin.js'), '--turn-frame', '--dry', '--inspect-cells', '--cell-rgb'], input=cv2.cvtColor(image, cv2.COLOR_BGR2RGBA).tobytes(),
                      stdout=sp.PIPE, stderr=sp.STDOUT, timeout=120)
        text = done.stdout.decode('utf-8', 'replace')
        self.assertRegex(text, r'POSITION_CELLS=0,4 5,4 ')
        self.assertNotIn('puzzle_outline_uncertain', text)
        self.assertEqual(sorted(marks.position_cells(frame)), [(0, 4), (5, 4)])   # marks.py (the gate) and the reader see the same cells


Badges = namedtuple('Badges', 'accepted refused unsure')


class AcrossCaptures(unittest.TestCase):
    """PreTouch._position with an injected badge reader: the rule over several captures (no frame is read)."""

    def gate(self, readings, letters, final_at=None):
        """READINGS: one dict {cell: letter or None} per capture; the badge reader gives the confident ones. Returns the result of each capture ('ok' or the refusal)."""
        frames = iter(readings)
        pre = special_cells.PreTouch(None, review=Path('.'), plan_text='', badger=lambda frame: Badges({c: v for c, v in next(frames).items() if v}, {}, {}))
        pre.letters = dict(letters)
        results = []
        class Found:
            position = {(0, 4): None}
            skulls = set()
            go = end = None
            noentry = locked = {}
        readings = [{**reading, (1, 4): 'w', (2, 4): 'h'} for reading in readings]   # the other cells of the board read as eye badges (it is a badge board)
        for i, reading in enumerate(readings):
            pre._final = i == len(readings) - 1 if final_at is None else i >= final_at
            pre.badge_now = {c: v for c, v in reading.items() if v}
            pre.badge_cells = ({c: v for c, v in readings[0].items() if v}, set())
            pre._flagged = [(0, 4, 'Badge?Water/Dark')]
            pre._user_kind_handling = lambda state: (special_cells.ORDINARY_HANDLING, '')
            try:
                pre._position(np.zeros((1170, 540, 3), np.uint8), Found, {(0, 4)}, type('Seen', (), {'cells': {}})())
                results.append('ok')
            except special_cells.Refused as refusal:
                results.append(str(refusal))
        return results, pre

    def test_read_once_confident_then_unreadable_passes_when_the_plan_agrees(self):
        results, pre = self.gate([{(0, 4): 'w'}, {(0, 4): None}], {(0, 4): 'w'})
        self.assertEqual(results, ['ok', 'ok'])
        self.assertTrue(any('read with confidence on an earlier capture' in n for n in pre.notes))

    def test_unreadable_first_then_confident_passes(self):
        results, _ = self.gate([{(0, 4): None}, {(0, 4): 'w'}], {(0, 4): 'w'})
        self.assertEqual(results, ['ok', 'ok'])   # pending in the preflight, read in the veto

    def test_never_confident_is_refused_by_the_last_capture(self):
        results, _ = self.gate([{(0, 4): None}, {(0, 4): None}], {(0, 4): 'w'})
        self.assertEqual(results[0], 'ok')
        self.assertIn('no confident badge colour in any capture', results[1])

    def test_a_wrong_plan_letter_is_refused_when_a_capture_read_the_colour(self):
        results, _ = self.gate([{(0, 4): 'w'}, {(0, 4): None}], {(0, 4): 'f'})
        self.assertIn('The plan has f', results[0])

    def test_two_captures_with_two_confident_colours_are_refused(self):
        results, _ = self.gate([{(0, 4): 'w'}, {(0, 4): 'd'}], {(0, 4): 'w'})
        self.assertIn('with confidence on different captures', results[1])


if __name__ == '__main__':
    unittest.main()
