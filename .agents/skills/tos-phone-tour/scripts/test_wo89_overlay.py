"""Work order 89, item 7: the full-board overlay 血浴地型 is a NAMED board state; a capture on which the reader stopped says why.

Replay-proven on the recorded frames (main folder phone/screenshots, read only; skipped when they are not there):
  gods-night/b/c41.ref.raw and its gate capture (諸神 W7 m41: all 30 cells under the red overlay; the commander sent it with the exception rule),
  gods-night/b/drag-gate-1797320399235565500.raw (為歌姬獻上喝采 W1 m90: the dim end of the bracket pulse, the node reader stops with ABORT=puzzle_outline_uncertain).
This item OPENS NOTHING: the reader is not confident under the overlay (m41: the refusal listed Wood and Water! on an all-Water board), so the gate refuses, now with one named line.
"""
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile
import unittest

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / 'phone/tools'))
import marks
import special_cells
from test_wo89_position import P01, empty_store, fill_store


def main_shots():
    found = [Path(os.environ['TOS_SHOTS'])] if os.environ.get('TOS_SHOTS') else [ROOT / 'phone/screenshots']
    done = sp.run(['git', '-C', str(ROOT), 'rev-parse', '--path-format=absolute', '--git-common-dir'], capture_output=True, text=True)
    if done.returncode == 0:
        found.append(Path(done.stdout.strip()).parent / 'phone' / 'screenshots')
    return next((c for c in found if (c / 'gods-night' / 'b').is_dir()), None)


SHOTS = main_shots()
B = SHOTS / 'gods-night' / 'b' if SHOTS else None


def raw_frame(path):
    return cv2.cvtColor(np.frombuffer(Path(path).read_bytes(), np.uint8).reshape(1170, 540, 3), cv2.COLOR_RGB2BGR)


@unittest.skipIf(B is None or not (B / 'c41.ref.raw').is_file(), 'the recordings of 2026-12-15 are not on this machine')
class Bloodbath(unittest.TestCase):
    def test_the_overlay_of_w7_is_recognised_on_both_captures(self):
        for name in ('c41.ref.raw', 'drag-gate-1797282208230824700.raw'):
            frame = raw_frame(B / name)
            self.assertTrue(marks.find_bloodbath(frame), name)
            self.assertGreaterEqual(min(sorted(marks.bloodbath_shares(frame))[2:]), 0.30 - 0.01, name)   # the third smallest cell: the margin against every other frame is large

    def test_plain_and_marked_boards_are_not_the_overlay(self):
        """Badge boards, GO/END boards, position-bracket boards and a shocked board of the same stage and the next one."""
        for name in ('c37.ref.raw', 'c44.ref.raw', 'c32.ref.raw', 'cd90.ref.raw', 'cd90b.ref.raw', 'drag-gate-1797320430116221200.raw'):
            self.assertFalse(marks.find_bloodbath(raw_frame(B / name)), name)
        for sub in sorted((SHOTS / 'arena-1214' / 'cmd').glob('*.ref.raw'))[:25]:
            self.assertFalse(marks.find_bloodbath(raw_frame(sub)), sub.name)

    def test_the_gate_names_the_state_and_refuses_before_any_reader_run(self):
        """The reader is replaced by one that fails: the named refusal comes first (no node run, no cell list of 30 wrong colours)."""
        def no_reader(frame, timeout=10, detail=False):
            raise AssertionError('the reader must not run on a bloodbath board')
        with tempfile.TemporaryDirectory() as tmp:
            ref = Path(tmp) / 'ref.raw'
            ref.write_bytes(cv2.cvtColor(raw_frame(B / 'c41.ref.raw'), cv2.COLOR_BGR2RGB).tobytes())
            pre = special_cells.PreTouch(ref, review=Path(tmp) / 'review', inspector=no_reader, plan_text='')
            with self.assertRaises(special_cells.Refused) as caught:
                pre.preflight()
            self.assertIn('Board state 血浴地型', str(caught.exception))
            self.assertIn('HAND', str(caught.exception))
            with self.assertRaises(special_cells.Refused) as live:
                pre.veto(raw_frame(B / 'drag-gate-1797282208230824700.raw'))
            self.assertIn('Board state 血浴地型', str(live.exception))

    def test_nothing_is_opened_the_old_reader_refusal_is_still_the_fallback(self):
        """A frame that is not the overlay takes the old path: here the plain GO board gives no bloodbath line."""
        with tempfile.TemporaryDirectory() as tmp:
            ref = Path(tmp) / 'ref.raw'
            ref.write_bytes(cv2.cvtColor(raw_frame(B / 'c37.ref.raw'), cv2.COLOR_BGR2RGB).tobytes())
            pre = special_cells.PreTouch(ref, review=Path(tmp) / 'review', inspector=lambda f, timeout=10, detail=False: [], plan_text='')
            try:
                pre.preflight()
            except special_cells.Refused as refusal:
                self.assertNotIn('血浴地型', str(refusal))


@unittest.skipIf(B is None or not (B / 'drag-gate-1797320399235565500.raw').is_file() or not P01.is_file(), 'the recordings of 2026-12-12 and 2026-12-15 are not on this machine')
class ReaderStopped(unittest.TestCase):
    def test_the_dim_capture_is_read_now_where_it_used_to_stop_the_reader(self):
        old = os.environ.get('TOS_CELLS_DATA')
        os.environ['TOS_CELLS_DATA'] = str(SHOTS.parent / 'datasets' / 'cells')
        real = special_cells._REAL_INSPECT
        patched = special_cells.inspect
        special_cells.inspect = lambda frame, timeout=120, detail=False: real(frame, timeout=max(timeout, 120), detail=detail)
        try:
            text = (B / 'm90.plan').read_text(encoding='utf-8')
            with tempfile.TemporaryDirectory() as tmp:
                ref = Path(tmp) / 'ref.raw'
                ref.write_bytes(cv2.cvtColor(raw_frame(B / 'cd90b.ref.raw'), cv2.COLOR_BGR2RGB).tobytes())
                review = empty_store(tmp)
                fill_store(review, P01)
                pre = special_cells.PreTouch(ref, review=review, inspector=special_cells.inspect, badger=special_cells.badges_of, plan_text=text)
                pre.preflight()
                # Work order 93 (item 5): the reader sees both bracket cells on this dim capture now (phone/puzzle-outline.js dim rule), so it no longer stops with
                # puzzle_outline_uncertain; the veto passes because the reference read the badge colour of 0,4 with confidence (test_wo93_position.py).
                pre.veto(raw_frame(B / 'drag-gate-1797320399235565500.raw'))
                caught = None
        finally:
            special_cells.inspect = patched
            if old is None:
                os.environ.pop('TOS_CELLS_DATA', None)
            else:
                os.environ['TOS_CELLS_DATA'] = old
        self.assertIsNone(caught)   # before work order 93: Refused 'ABORT=puzzle_outline_uncertain ... Capture again' (and before 89: 'The eye-badge cells changed between the captures ... now none')


if __name__ == '__main__':
    unittest.main()
