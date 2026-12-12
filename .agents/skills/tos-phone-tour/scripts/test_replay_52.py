"""Work order 52 acceptance: replay every saved refusal frame of the arena runs through the real pipeline
(raw frame -> enhanced_marks -> solver dry run -> turn.ordinary). Data from the main folder (TOS_SHOTS, TOS_REVIEW,
TOS_CELLS_DATA); the tests skip when the frames are absent. No device, no touch."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import drag
import subprocess_cache
import turn

# Work order 78: the node solver calls are cached (subprocess_cache.py; keyed on the arguments, the frame and every solver file; FREEZE_CACHE=strict in run-tests.js).
subprocess_cache.install(cache_file=Path(__file__).resolve().parent/'fixtures/replay-52-subprocess-cache.json')

SHOTS = Path(os.environ.get('TOS_SHOTS') or turn.PHONE / 'screenshots')
ARENA = SHOTS / 'arena-task'
LIVE = SHOTS / 'arena-1209'
# Boards that must pass with no user answer: rule a for plain cells, rule c for a confident enhanced rune (g4 has one).
PASS = ('run7/t1', 'run7/t2', 'run7/t3', 'run7/t4', 'run7/t5', 'run9/d1', 'run10/e2', 'run11/g2', 'run11/g4',
        'run12/h1', 'run13/i1', 'run13/i2')
# Boards with an enhanced rune that needs rule b (a fresh answer) or c: run7 t7 passes by rule c with the classifier;
# run8 c2/c3 (enhanced Wood at 1,3), run9 d3 (enhanced Wood under a skull) and run12 h3 (2,2) need the answered kind (work order 62:
# Wood has its signature now and an answered enhanced crop of the colour teaches the kind; without an answer they stop).
ANSWER_OR_ENHANCED = ('run7/t7',)
# Work order 57: arena 5 wave 1 (18 inexact cells, plain board); the edge-line guard refused 1,0 / 3,0 / 1,2 though all was plain.
PASS_1209 = ('z1', 'z1b', 'z1c', 'z1d')
NEED_ANSWER = ('run8/c2', 'run8/c3', 'run9/d3', 'run12/h3')


def labelled(name):
    """(frame, solver labels, enhanced mark lines) of one saved board."""
    path = (LIVE if name in PASS_1209 else ARENA) / (name + '.ref.raw')
    frame = drag.raw_frame(path.read_bytes())
    marks, lines = turn.enhanced_marks(frame, answers=[])
    cmd = ['node', str(turn.PHONE / 'autospin.js'), '--spin-frame', '--dry', '--raw-board-log', '--first-combos=5+',
           *turn.merge_mark_cells([], marks)]
    result = subprocess.run(cmd, input=turn.frame_input(frame), capture_output=True, timeout=120)
    if result.returncode:
        raise turn.Stop('solver: ' + result.stdout.decode('utf-8', 'replace').strip().splitlines()[-1][:100])
    _, labels = turn.parse_plan(0, result.stdout.decode('utf-8-sig'))
    return frame, labels, lines


def replay(name):
    frame, labels, lines = labelled(name)
    return turn.ordinary(drag.board(frame), labels, turn.atlas(), answers=[]), lines


class Replay(unittest.TestCase):
    def need(self, names):
        if not all((ARENA / (n + '.ref.raw')).is_file() for n in names):
            self.skipTest('arena-task frames not found (set TOS_SHOTS to the main folder phone/screenshots)')

    def test_plain_boards_pass_without_an_answer(self):
        self.need(PASS)
        for name in PASS:
            with self.subTest(name):
                notes, _ = replay(name)
                self.assertTrue(notes and all('rule a' in n or 'rule c' in n for n in notes), notes)   # no answer was given: never rule b

    def test_arena_1209_plain_board_passes_without_an_answer(self):
        if not all((LIVE / (n + '.ref.raw')).is_file() for n in PASS_1209):
            self.skipTest('arena-1209 frames not found (set TOS_SHOTS to the main folder phone/screenshots)')
        for name in PASS_1209:
            with self.subTest(name):
                notes, _ = replay(name)
                self.assertTrue(len(notes) == 18 and all('rule a' in n for n in notes), notes)

    def test_enhanced_boards_pass_by_rule_c_or_stop_for_an_answer(self):
        self.need(ANSWER_OR_ENHANCED + NEED_ANSWER)
        data = Path(os.environ.get('TOS_CELLS_DATA') or turn.PHONE / 'datasets/cells')
        if data.is_dir():
            for name in ANSWER_OR_ENHANCED:
                with self.subTest(name):
                    notes, _ = replay(name)
                    self.assertTrue(any('rule c' in n for n in notes), notes)
        # Work order 62: without any saved answer of the kind `enhanced` the classifier alone cannot judge enhanced Wood or Water
        # (it knows no such crop): the strict refusal stays; never a guess.
        with tempfile.TemporaryDirectory() as empty, patch.dict(os.environ, {'TOS_REVIEW': empty}):
            for name in NEED_ANSWER:
                with self.subTest(name), self.assertRaises(turn.Stop):
                    replay(name)

    def test_the_answered_kind_enhanced_covers_the_weapon_stage_frames(self):
        """Work order 62 (b): the user answered enhanced Wood, Water and Dark cells once; the same kind in another cell and
        animation phase (run8 c2/c3 Wood 1,3, run9 d3 Wood 0,0 under a skull, run12 h3 Water 2,2) now passes by rule c."""
        self.need(NEED_ANSWER)
        review = Path(os.environ.get('TOS_REVIEW') or turn.PHONE / 'datasets/review')
        if not (review / 'labels.csv').is_file():
            self.skipTest('no review sheet (set TOS_REVIEW to the main folder phone/datasets/review)')
        data = Path(os.environ.get('TOS_CELLS_DATA') or turn.PHONE / 'datasets/cells')
        if not data.is_dir():
            self.skipTest('no cell classifier data (set TOS_CELLS_DATA)')
        for name in NEED_ANSWER:
            with self.subTest(name):
                notes, _ = replay(name)
                self.assertTrue(any('rule c' in n and 'enhanced rune at' in n for n in notes), notes)
    # --- work order 62, review 57 (Medium 1 and 2): the shimmer branch of the edge-line guard ---
    def test_a_faint_dotted_outline_on_the_shimmering_board_stops(self):
        """arena-1209 z1d (18 inexact plain cells): a 1 px dotted outline (dots every 5 px at the lines 2 and 87, contrast 23,
        32 and 64) added to the plain Wood 3,0 and the plain Heart 1,0 was accepted by rule a before; it must stop now, and
        the four z1 frames still pass (test_arena_1209_plain_board_passes_without_an_answer)."""
        if not (LIVE / 'z1d.ref.raw').is_file():
            self.skipTest('arena-1209 frames not found (set TOS_SHOTS to the main folder phone/screenshots)')
        import numpy as np
        frame, labels, _ = labelled('z1d')
        gallery = turn.atlas()
        for cell in ((3, 0), (1, 0)):
            for contrast in (23, 32, 64):
                with self.subTest(cell=cell, contrast=contrast):
                    board = drag.board(frame).copy()
                    tile = turn.tiles(board)[6 * cell[1] + cell[0]]
                    outlined = tile.astype(np.int16)
                    for i in range(0, 90, 5):
                        for y, x in ((2, i), (87, i), (i, 2), (i, 87)):
                            outlined[y, x] += contrast
                    tile[:] = np.clip(outlined, 0, 255).astype(np.uint8)
                    with self.assertRaisesRegex(turn.Stop, f'unknown_or_special_cell:{cell[0]},{cell[1]}'):
                        turn.ordinary(board, labels, gallery, answers=[])

    def test_saved_skulls_never_pass_on_the_shimmering_board(self):
        """The sweep of test_turn puts ONE special tile on 29 exact cells (the strict branch). Here the tiles of the saved
        skulls and Pandora marks (b-now-board 5,0 and 0,0, w5-board 5,0 and 0,0, ...) go on the real shimmering board z1d.
        With the rule of work order 57 four of them (the Heart skulls at 0,0) were accepted; none is now."""
        import sweep_special_cells
        from unittest.mock import patch
        base = sweep_special_cells.shimmer_base(SHOTS)
        if base is None:
            self.skipTest('arena-1209 frames not found (set TOS_SHOTS to the main folder phone/screenshots)')
        review = Path(os.environ.get('TOS_REVIEW') or turn.PHONE / 'datasets/review')
        with patch.object(turn, 'enhanced_letters', return_value={}):
            checked, accepted = sweep_special_cells.sweep(review, SHOTS, limit=None, log=lambda m: None, base=base,
                                                          select=lambda name: 'skull' in name.lower() or 'pandora' in name.lower())
        self.assertGreaterEqual(checked, 30)
        self.assertEqual(accepted, [])


if __name__ == '__main__':
    unittest.main()
