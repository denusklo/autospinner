"""Work order 35: drag.py refuses an unknown or special rune unless the user answered for those pixels.

Fixture: the eval-2 S3 frame (arena wave 5, cell 3,4 is a shocked Water that autospin reads as
`Water^`). Only the board rows are kept. The Node reader is real; no device is touched.
"""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT/'phone/tools'))
import drag
import special_cells
import known_states
from feedback import record
from review_queue import change, human_label, register
from rune_data import cells, digest, frame as rune_frame

FIXTURE = HERE/'fixtures/s3-special-water.png'
CELL = (3, 4)


class SpecialCells(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data = Path(tmp.name)
        self.review = self.data/'review'
        self.frame = cv2.imread(str(FIXTURE))
        self.assertEqual(self.frame.shape, (1170, 540, 3))

    def answer(self, base, state='shocked', handling='do not touch', hud=0):
        """A user page answer for the special cell, on a saved copy of the frame."""
        image = self.frame.copy(); image[0, 0] = hud  # another frame hash, same cell pixels
        pre = self.data/f'pre{hud}.png'
        self.assertTrue(cv2.imwrite(str(pre), image))
        tile = list(cells(rune_frame(pre, True)))[6*CELL[1]+CELL[0]]
        meta = dict(kind='cells', col=CELL[0], row=CELL[1], run='test', frame=digest(pre),
                    files={'pre': str(pre)}, flags=[])
        key = record(self.review, tile, meta)
        register(self.review, [key])
        human_label(self.review, key, dict(base=base, state=state, handling=handling))
        return key

    def pretouch(self, ref=None):
        path = ref or self.data/'ref.png'
        if ref is None:
            cv2.imwrite(str(path), self.frame)
        return special_cells.PreTouch(path, review=self.review)

    def test_reader_reports_the_special_cell(self):
        self.assertEqual(special_cells.inspect(self.frame), [(3, 4, 'Water^')])

    def test_refuses_without_an_answer(self):
        with self.assertRaises(special_cells.Refused) as caught:
            self.pretouch().preflight()
        text = str(caught.exception)
        self.assertIn('3,4', text); self.assertIn('ask_user.py', text); self.assertIn('No touch', text)

    def test_passes_with_a_matching_user_verified_answer(self):
        self.answer('water')
        pre = self.pretouch(); pre.preflight(); pre.veto(self.frame)

    def test_a_changed_cell_needs_its_own_answer(self):
        self.answer('water')
        pre = self.pretouch(); pre.preflight()
        live = self.frame.copy(); x, y = CELL
        live[620+90*y+3, 90*x+3] ^= 255  # one pixel inside the special cell
        with self.assertRaises(special_cells.Refused):
            pre.veto(live)

    def test_conflicting_answers_refuse(self):
        self.answer('water'); self.answer('fire', hud=7)
        with self.assertRaises(special_cells.Refused) as caught:
            self.pretouch().preflight()
        self.assertIn('no unique user answer', str(caught.exception))

    def test_a_chat_style_or_unknown_answer_does_not_cover(self):
        key = self.answer('water')
        change(self.review, lambda rows: rows[key].update(source='agent'))
        with self.assertRaises(special_cells.Refused):
            self.pretouch().preflight()

    def test_ordinary_board_needs_no_answer(self):
        plain = np.zeros((1170, 540, 3), np.uint8)
        plain[620:1070] = cv2.imread(str(HERE/'fixtures/turn-plain.png'))
        self.assertIsNone(special_cells.inspect(plain))

    def test_drag_refuses_before_touch_and_a_hand_written_board_cannot_bypass(self):
        run = self.data/'run'; run.mkdir()
        ref = run/'ref.png'; cv2.imwrite(str(ref), self.frame)
        plan = run/'plan.log'
        plan.write_text('\n'.join(f'[TOS] BOARD_ROW{i}=Water,Fire,Wood,Light,Dark,Heart' for i in range(5)) +
                        '\n[TOS] PATH=0,0 1,0\n[TOS] DRY_RUN=1\n', encoding='utf-8')
        reference = drag.read_board(ref)
        with patch.object(known_states, 'REVIEW', self.review), patch.object(drag, 'send_once') as send:
            code = drag.execute_plan(['adb'], run, ref, plan, [(0, 0), (1, 0)], reference)
            send.assert_not_called()
            self.assertEqual(code, 1)
            self.assertIn('ask_user.py', (run/'actions.log').read_text(encoding='utf-8'))
            self.answer('water')
            code = drag.execute_plan(['adb'], run, ref, plan, [(0, 0), (1, 0)], reference)
            send.assert_called_once()
            veto = send.call_args.kwargs['frame_veto']
        with patch.object(known_states, 'REVIEW', self.review):
            veto(self.frame)  # the same frame is covered

    def test_other_callers_already_refuse_every_special_cell(self):
        # turn.py and freeze_live.py accept only 30 ordinary runes; they need no answer lookup.
        turn_text = (HERE/'turn.py').read_text(encoding='utf-8')
        freeze_text = (HERE/'freeze_live.py').read_text(encoding='utf-8')
        self.assertTrue('unknown_or_special_cell' in turn_text and "if len(entries) != 30" in freeze_text)
        self.assertTrue('autospin calls this cell unknown' in freeze_text)


if __name__ == '__main__':
    unittest.main()
