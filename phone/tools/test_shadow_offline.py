"""Issue #106: a test and a replay on the fake phone add no row to the real shadow.jsonl, a live turn adds one, and the old rows of replays can be counted.
No phone, no recording and no real model: the data folder is a folder of the test, and TOS_CELLS_DATA names it, so that the tools take it for the real one."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import cv2
import numpy as np

import review_queue
import shadow_board
from train_cell_classifier import features

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / '.agents/skills/tos-phone-tour/scripts'))
import fake_device  # noqa: E402
import turn  # noqa: E402


class Rows(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.shots, self.data = Path(folder.name) / 'phone/screenshots', Path(folder.name) / 'phone/datasets/cells'
        self.picture = self.shots / 'run/turn-loop-1/turn-001.png'
        for path in (self.data, self.picture.parent):
            path.mkdir(parents=True)
        cv2.imwrite(str(self.picture), np.full((1170, 540, 3), 90, np.uint8))
        cell = np.full((180, 180, 3), 90, np.uint8)
        np.savez(self.data / 'model.npz', version=1, x=[features(cell)], base=['fire'], variant=['normal'], frame_hash=['unseen'])
        env = {k: v for k, v in os.environ.items() if k not in shadow_board.MARKERS + ('TOS_SHOTS',)}   # run-tests.js sets the marker of a test for this process too
        for target in (patch.dict(os.environ, {**env, 'TOS_CELLS_DATA': str(self.data)}, clear=True), patch.object(shadow_board, 'DATA', self.data)):
            target.start()
            self.addCleanup(target.stop)

    def rows(self):
        file = self.data / 'shadow.jsonl'
        return [json.loads(line) for line in file.read_text(encoding='utf-8').splitlines()] if file.exists() else []

    def test_the_program_of_a_turn_writes_its_row_live_and_none_on_the_fake_phone(self):
        """turn.shadow is what turn.py starts for each planned board: the real program in a process of its own."""
        with fake_device.environment('FAKE0001'):
            turn.shadow(self.picture)
        self.assertEqual(self.rows(), [])
        turn.shadow(self.picture)
        self.assertEqual([(r['run'], r['image']) for r in self.rows()], [('turn-loop-1', 'turn-001.png')])

    def test_the_markers_are_the_ones_of_the_review_store(self):
        for name in (*shadow_board.MARKERS, 'TOS_OTHER'):
            for value in ('1', 'x', '0', ' ', ''):
                with self.subTest(name=name, value=value), patch.dict(os.environ, {name: value}):
                    self.assertEqual(shadow_board.offline(self.data), review_queue.sandbox_on())
        self.assertFalse(shadow_board.offline(self.data))

    def test_a_marked_call_reads_the_board_and_writes_nothing_and_an_own_folder_gets_its_row(self):
        log = self.data.parent / 'reader.log'
        log.write_text('\n'.join(f'[TOS] BOARD_ROW{y}=' + ','.join(['Water'] * 6) for y in range(5)), encoding='utf-8')   # it differs from the model at each cell: a crop of each
        before = sorted(self.data.rglob('*'))
        with patch.dict(os.environ, {'TOS_EVAL_SANDBOX': '1'}):
            got = shadow_board.observe(self.picture, log=log, data=self.data)
            self.assertEqual((len(got['cells']), len(got['comparisons']['recognizer']['disagreements'])), (30, 30))
            self.assertEqual(sorted(self.data.rglob('*')), before)
            with patch.object(shadow_board, 'DATA', self.data.parent / 'another'):   # the folder belongs to the test: not the real one
                shadow_board.observe(self.picture, log=log, data=self.data)
        self.assertEqual((len(self.rows()), len(list(self.data.glob('disagreements/*/*.png')))), (1, 30))

    def test_the_rows_of_old_replays_are_found(self):
        shadow_board.observe(self.picture, data=self.data)
        live = self.rows()[0]
        replay = dict(live, run='turn-loop-2')   # its folder was a temporary one
        with (self.data / 'shadow.jsonl').open('a', encoding='utf-8') as f:
            f.write(json.dumps(replay) + '\n')
        self.assertEqual(shadow_board.count(self.data), ([live], [replay]))
        with self.assertRaisesRegex(ValueError, 'No recordings'):   # without the recordings each row would look like a replay
            shadow_board.count(self.data, self.shots / 'missing')


if __name__ == '__main__':
    unittest.main()
