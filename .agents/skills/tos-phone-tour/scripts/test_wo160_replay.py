"""Work order 160 (issue #144): recorded boards with the runes that the owner would set, through the real spin_one.run and the fake phone (replay160.py), up to the first touch-down packet. Needs the run
folders of the main folder; skipped without them. The whole table: `python replay160.py --after ROWS`."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import replay160  # noqa: E402
import replay93  # noqa: E402
import special_cells  # noqa: E402

CASES = {c['name']: c for c in replay160.frames()}
# a board with GO and END that the tools play by themselves (30 plain runes; the burst of GO at 5,0 reaches the rune at 4,0): the capture for the plan and the one before the touch
CASES['go'] = dict(name='go', file='gods-night/b/m137.ref.png', live='gods-night/b/drag-gate-1797329206351100200.raw', options=[], rules=True)
GRID, FROZEN = 'gods-night/b/m368', 'pandora-20261204-002729/box1-plan'
WEATHERED, SKULL, CURSE, BADGE = 'probe-stage-20261204-1416/w5-plan', 'relic-run/w4plan', 'gods-night/b/m303b', 'gods-night/b/w1h'   # (no enhanced rune on the first one: the local cell model is not needed)
HAVE = replay160.shots() is not None and all(name in CASES and all((replay160.shots() / (CASES[name][key] or CASES[name]['file'])).is_file() for key in ('file', 'live'))
                                             for name in (WEATHERED, SKULL, CURSE, BADGE, GRID, FROZEN, 'go')) and (replay93.REVIEW.parent / 'cells').is_dir()


class Table(unittest.TestCase):
    def test_the_truth_file_holds_the_99_frames_of_61_boards(self):
        data = replay160.truth()
        self.assertEqual((len(data['frames']), len(data['boards']), len({f['board'] for f in data['frames']})), (99, 61, 61))
        for name, board in data['boards'].items():
            if board['rows'] is None:
                self.assertTrue(board['note'], name)
                continue
            self.assertEqual([len(row) for row in board['rows']], [6] * 5, name)
            self.assertFalse(set(''.join(board['rows'])) - set('wfgldh?'), name)
        for frame in data['frames']:
            rows = data['boards'][frame['board']]['rows']
            for cell, by, reader, letter, marks in frame['stops']:
                x, y = map(int, cell.split(','))
                self.assertEqual(letter, rows[y][x] if rows else '?', (frame['name'], cell))
                self.assertIn(by, ('reader', 'cell check'))

    def test_no_table_without_the_saved_answers(self):
        """The first table was made with an empty store: 14 of its frames stopped for want of answers that exist."""
        with tempfile.TemporaryDirectory() as tmp:   # the program as it is started, in a process of its own: nothing of this file has set a path for it
            for folder in (Path(tmp) / 'absent', Path(tmp)):
                done = subprocess.run([sys.executable, '-B', str(HERE / 'replay160.py'), '--after', str(Path(tmp) / 'rows')], env={**os.environ, 'TOS_REVIEW': str(folder)}, capture_output=True, text=True,
                                      encoding='utf-8', errors='replace', timeout=120)
                self.assertEqual((done.returncode, done.stderr.strip()[:len('no saved answer counts in ')]), (1, 'no saved answer counts in '), done.stderr[-600:])
            self.assertFalse((Path(tmp) / 'rows').exists())


@unittest.skipUnless(HAVE, 'the recordings of the main folder are not on this machine')
class Recorded(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        """The cell model of the main folder and more time for the node reader, as the replay tests of order 107 have them: a worktree has no model, and then a glowing rune of the GO board is asked about."""
        cls.before = os.environ.get('TOS_CELLS_DATA'), special_cells.inspect
        replay93.use_main_classifier()

    @classmethod
    def tearDownClass(cls):
        model, special_cells.inspect = cls.before
        os.environ.pop('TOS_CELLS_DATA', None)
        if model is not None:
            os.environ['TOS_CELLS_DATA'] = model

    def play(self, name, owner=None, rules=None):
        case, root = CASES[name], replay160.shots()
        return replay160.play(root / case['file'], root / (case['live'] or case['file']), case['options'] if case['rules'] else ['--shield-rule=keep_one'], owner)

    def test_a_weathered_rune_plays_as_the_owner_says_and_the_move_goes_out(self):
        self.assertEqual(self.play(WEATHERED).text, 'unknown_or_special_cell:4,3')
        for touch in (True, False):
            got = self.play(WEATHERED, {(4, 3): ('f', touch)})
            self.assertEqual((got.end, got.early, got.live, got.letters['4,3']), ('path', 'go', 'go', 'f'), got.text)
            self.assertFalse(not touch and '4,3' in got.path.split())
        wrong = self.play(WEATHERED, {(4, 3): ('w', True)})
        self.assertEqual((wrong.end, wrong.letters['4,3'], wrong.live), ('path', 'w', 'go'))

    def test_a_skull_opens_only_without_a_touch(self):
        name = SKULL
        self.assertRegex(self.play(name, {(0, 0): ('w', True)}).text, '^owner_cell_mark:0,0 skull: ')
        got = self.play(name, {(0, 0): ('w', False)})
        self.assertEqual((got.end, got.early, got.live), ('path', 'go', 'go'), got.text)
        self.assertNotIn('0,0', got.path.split())

    def test_a_badge_whose_colour_the_reader_cannot_tell(self):
        name = BADGE
        self.assertRegex(self.play(name).text, r'ABORT=unknown-or-special 2,1:Badge\?Heart/Fire')
        got = self.play(name, {(2, 1): ('h', True)})
        self.assertEqual((got.end, got.early), ('path', 'go'), got.text)

    def test_a_curse_stays_closed(self):
        for touch in (True, False):
            self.assertRegex(self.play(CURSE, {(2, 0): ('d', touch)}).text, '^owner_cell_mark:2,0 curse: ')

    def test_a_board_under_the_green_grid_takes_no_set_rune(self):
        """3,3 shows a clean Water: the grid is faint there (review 161: no marked cell may pass)."""
        for cells in ({(3, 3): ('w', True)}, {(3, 3): ('w', False)}):
            self.assertRegex(self.play(GRID, cells).text, r'^grid_with_mark: .* runes that the owner set at 3,3\. ')   # with work order 164: spin_one.take_grid says it before any reader

    def test_a_frozen_heart_of_the_recording_is_refused(self):
        """Review 161, High: pandora box1 1,2 (`Dark+`): the word `Heart` was taken, with a touch and without one."""
        for touch in (True, False):
            self.assertRegex(self.play(FROZEN, {(1, 2): ('h', touch)}).text, '^owner_cell_mark:1,2 unclear: ')

    def test_next_to_the_go_mark_the_capture_before_the_touch_is_another_picture(self):
        """The burst of GO reaches the rune at 4,0 and moves. The comparison of a GO/END board allows that (marked_board.check: the twin without a set cell goes out); the word of the owner is about the
        pixels that he saw. A set rune far from the marks goes out."""
        twin = self.play('go')
        self.assertEqual((twin.end, twin.early, twin.live), ('path', 'go', 'go'), twin.text)
        far = self.play('go', {(0, 4): (twin.letters['0,4'], True)})
        self.assertEqual((far.end, far.early, far.live, far.path), ('path', 'go', 'go', twin.path), far.text)
        near = self.play('go', {(4, 0): (twin.letters['4,0'], True)})
        self.assertEqual((near.end, near.early, near.path), ('path', 'go', twin.path), near.text)
        self.assertRegex(near.live, r'The board changed after planning: a rune that the owner set does not show the pixels of the planning capture \(4,0: \d+ of 8100 changed\)')


if __name__ == '__main__':
    unittest.main()
