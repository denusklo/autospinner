"""Issue #177: the orange no-entry sign over a Light rune (消光禁咒). The board is a recorded one (gods-night/b/m144.ref.png); the picture of the sign comes from its cells 1,0 and 2,2, so 1,4 and 3,4 are the proof.
The grey sign and what the tools do with a blocked colour: test_wo127.py."""
from pathlib import Path
import unittest
from unittest.mock import patch

import cv2
import numpy as np

import scratch
import marks
import special_cells
import test_wo127 as tools
import turn

setUpModule, tearDownModule = scratch.module_fixtures()
HERE = Path(__file__).resolve().parent
SIGNS = [(1, 0), (2, 2), (1, 4), (3, 4)]
PLAIN = cv2.imread(str(HERE / 'fixtures' / 'turn-plain.png'))   # 30 plain runes, letters turn.PLAIN


def frame(board):
    out = np.zeros((1170, 540, 3), np.uint8)
    out[620:1070] = board
    return out


def signed():
    return frame(cv2.imread(str(HERE / 'fixtures' / 'marks' / 'orange-board.png')))


def stats(picture):
    return {(x, y): marks.disc_stats(picture, x, y) for y in range(5) for x in range(6)}


class Reader(unittest.TestCase):
    def test_every_signed_light_rune_is_named(self):
        self.assertEqual(marks.find_noentry(signed()), dict.fromkeys(SIGNS, 'Light'))
        self.assertEqual(marks.noentry_weak(signed()), {})   # the grey picture has nothing to say about them

    def test_a_light_rune_without_the_sign_is_not(self):
        """A plain Light rune scores 0.90 to 0.91 against the picture, so its hue decides too; a dimmed screen changes the value of the rune and not its hue."""
        for picture in (frame(PLAIN), frame((PLAIN * 0.7).astype(np.uint8))):
            self.assertGreater(marks.noentry_scores(picture, 'noentry-light').max(), 0.85)
            self.assertEqual(marks.orange_signs(picture, stats(picture)), {})
            with patch.object(marks, 'ORANGE_MIN', 0.85):
                self.assertEqual(marks.orange_signs(picture, stats(picture)), {}, 'the hue alone')
        self.assertEqual(marks.find_noentry(frame(PLAIN)), {})

    def test_the_picture_decides_and_not_the_colour_alone(self):
        """A cell with the hue, the saturation and the value of the sign, and without its ring and its bar."""
        picture = signed()
        cell = picture[620:710, 90:180]
        cell[15:75, 15:75] = np.median(cell[15:75, 15:75].reshape(-1, 3), axis=0)
        found = marks.find_noentry(picture)
        self.assertNotIn((1, 0), found)
        self.assertEqual(len(found), 3)


class Rule(unittest.TestCase):
    """The reader names the sign. Whether a board with it is played is the word of the user for this colour; today he has answered for Water alone."""
    def board(self):
        """The plain board with the signed runes in the places of its Light runes."""
        picture, source = frame(PLAIN), signed()
        cells = [(i % 6, i // 6) for i, letter in enumerate(turn.PLAIN) if letter == 'l']
        for n, (x, y) in enumerate(cells):
            sx, sy = SIGNS[n % 4]
            picture[620 + 90 * y:710 + 90 * y, 90 * x:90 * x + 90] = source[620 + 90 * sy:710 + 90 * sy, 90 * sx:90 * sx + 90]
        return picture, cells

    def test_without_his_answer_the_board_stops_by_name(self):
        with patch.object(special_cells, 'noentry_answered', lambda colour, *a, **k: (colour == 'Water', 'no user answer')):
            with self.assertRaisesRegex(turn.Stop, r'no_solvable_answer_missing:.*a Light rune under a no-entry sign'):
                turn.mark_info(self.board()[0])

    def test_with_it_the_plan_dissolves_no_light_rune(self):
        picture, cells = self.board()
        with patch.object(special_cells, 'noentry_answered', lambda colour, *a, **k: (colour in ('Water', 'Light'), 'no answer')):
            marked, path, labels, text = tools.plan_of(picture)
            self.assertEqual((marked['blocked'], sorted(marked['exempt'])), (['Light'], sorted(cells)))
            self.assertIn('--no-solvable=l', marked['flags'])
            self.assertRegex(text, r'NO_SOLVABLE_RESULT=Light:0 ok')
            turn.check_marked_plan(marked, path, labels, text, {})
            tools.gate(picture, text, path)


if __name__ == '__main__':
    unittest.main()
