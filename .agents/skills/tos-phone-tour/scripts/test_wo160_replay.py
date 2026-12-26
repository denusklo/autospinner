"""Work order 160 (issue #144): recorded boards with the runes that the owner would set, through the real spin_one.run and the fake phone (replay160.py), up to the first touch-down packet. Needs the run
folders of the main folder; skipped without them. The whole table: `python replay160.py --after ROWS`."""
import re
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import replay160  # noqa: E402

CASES = {c['name']: c for c in replay160.frames()}
NEEDED = ('arena-run-20261203-193524/b4/fire-plan', 'relic-run/w4plan', 'gods-night/b/m303b', 'gods-night/b/p5', 'gods-night/b/w1h')
HAVE = all(name in CASES and (replay160.shots() / (CASES[name]['live'] or CASES[name]['file'])).is_file() for name in NEEDED)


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


@unittest.skipUnless(HAVE, 'the recordings of the main folder are not on this machine')
class Recorded(unittest.TestCase):
    def play(self, name, owner=None, rules=None):
        case, root = CASES[name], replay160.shots()
        return replay160.play(root / case['file'], root / (case['live'] or case['file']), case['options'] if case['rules'] else ['--shield-rule=keep_one'], owner)

    def test_a_weathered_rune_plays_as_the_owner_says_and_the_move_goes_out(self):
        name = 'arena-run-20261203-193524/b4/fire-plan'
        self.assertEqual(self.play(name).text, 'unknown_or_special_cell:5,2')
        for touch in (True, False):
            got = self.play(name, {(5, 2): ('w', touch)})
            self.assertEqual((got.end, got.early, got.live, got.letters['5,2']), ('path', 'go', 'go', 'w'), got.text)
            self.assertFalse(not touch and '5,2' in got.path.split())
        wrong = self.play(name, {(5, 2): ('f', True)})
        self.assertEqual((wrong.end, wrong.letters['5,2'], wrong.live), ('path', 'f', 'go'))

    def test_a_skull_opens_only_without_a_touch(self):
        name = 'relic-run/w4plan'
        self.assertRegex(self.play(name, {(0, 0): ('w', True)}).text, '^owner_cell_mark:0,0 skull: ')
        got = self.play(name, {(0, 0): ('w', False)})
        self.assertEqual((got.end, got.early, got.live), ('path', 'go', 'go'), got.text)
        self.assertNotIn('0,0', got.path.split())

    def test_a_badge_whose_colour_the_reader_cannot_tell(self):
        name = 'gods-night/b/w1h'
        self.assertRegex(self.play(name).text, r'ABORT=unknown-or-special 2,1:Badge\?Heart/Fire')
        got = self.play(name, {(2, 1): ('h', True)})
        self.assertEqual((got.end, got.early), ('path', 'go'), got.text)

    def test_a_curse_stays_closed(self):
        for touch in (True, False):
            self.assertRegex(self.play('gods-night/b/m303b', {(2, 0): ('d', touch)}).text, '^owner_cell_mark:2,0 curse: ')

    def test_next_to_the_go_mark_the_capture_before_the_touch_is_another_picture(self):
        """The burst of GO reaches the rune at 1,4 and moves. The comparison of a GO/END board allows that (marked_board.check); the word of the owner is about the pixels that he saw."""
        got = self.play('gods-night/b/p5', {(1, 4): ('w', True)})
        self.assertEqual((got.end, got.early), ('path', 'go'), got.text)
        self.assertRegex(got.live, r'The board changed after planning: a rune that the owner set does not show the pixels of the planning capture \(1,4: \d+ of 8100 changed\)')


if __name__ == '__main__':
    unittest.main()
