"""Issue #93: turn.py on the free custom stage. Its clock and its pause sign move, so two captures of one board are never equal; the scene rule for it (turn.preview_scene) looks at what stands still.

The core tests put the pieces of fixtures/issue93/enemies.png on an empty screen with the bright key of the free stage. The replay takes every recorded pair (planning picture, picture before the touch)."""
import json
import os
from pathlib import Path
import sys
import unittest

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import make_preview_scene  # noqa: E402
import replay133  # noqa: E402
import screen  # noqa: E402
import turn  # noqa: E402

FOLDER = HERE / 'fixtures' / 'issue93'
PLAN, TOUCH, OTHER, GONE = range(4)
SHOTS = replay133.shots()


def screen_with(piece, key='lit'):
    """An empty screen of the free stage with the PIECE of the fixture in its box, the key and a strip of a full team HP."""
    y, Y, x, X = turn.PREVIEW_ENEMY
    frame = np.zeros((1170, 540, 3), np.uint8)
    frame[y:Y, x:X] = cv2.imread(str(FOLDER / 'enemies.png'))[:, piece * (X - x):(piece + 1) * (X - x)]
    x1, y1, x2, y2 = screen.PREVIEW_AT
    frame[y1:y2, x1:x2] = cv2.imread(str(screen.PREVIEW_KEY)) // (1 if key == 'lit' else 2)
    frame[596:620, turn.HP_BAR[0]:turn.HP_BAR[1] + 1] = 200
    return frame


def reason(before, after, *readings):
    """The stop of the scene check, or None."""
    try:
        turn.same_scene(before, after, *readings)
    except turn.Stop as e:
        return str(e)
    return None


class TheScene(unittest.TestCase):
    def setUp(self):
        self.plan, self.touch = screen_with(PLAN), screen_with(TOUCH)

    def test_the_two_pictures_of_a_move_pass(self):
        self.assertFalse(np.array_equal(self.plan, self.touch))
        self.assertIsNone(reason(self.plan, self.touch))
        turn.preview_bars(self.plan, self.touch, still=True)

    def test_the_clock_and_the_pause_sign_do_not_count(self):
        self.touch[104:120, 222:300] = 255
        self.touch[107:120, 16:41] = 255
        self.assertIsNone(reason(self.plan, self.touch))

    def test_another_enemy_stops(self):
        for piece in (OTHER, GONE):
            self.assertIn('preview_enemy_changed: the picture of the enemy', reason(self.plan, screen_with(piece)))

    def test_a_small_enemy_in_a_large_landscape(self):
        """The one enemy is small. The edges of the landscape hide him from the rule for the whole panel (that of the arena), so his own box decides."""
        other = screen_with(OTHER)
        for frame in (self.plan, self.touch, other):
            frame[140:268:6, :] = 255   # (below the key)
            frame[270:475:6, :148] = frame[270:475:6, 392:] = 255
        self.assertLess(turn.edge_miss(self.plan[120:503], other[120:503]), turn.ARENA_LIMITS['enemy'])
        self.assertIsNone(reason(self.plan, self.touch))
        self.assertIn('preview_enemy_changed: the picture of the enemy', reason(self.plan, other))

    def test_a_field_without_colours_stops(self):
        for frame in (self.plan, self.touch):
            grey = cv2.cvtColor(frame[120:503], cv2.COLOR_BGR2GRAY)
            frame[134:503] = grey[14:, :, None]   # (below the key)
        self.assertIn('the field has other colours', reason(self.plan, self.touch))

    def test_a_dim_key_has_no_rule_of_its_own(self):
        """A dialog, the popup of the enemy and the banner of a wave dim the key. Then every pixel counts, as before."""
        for before, after in ((self.plan, screen_with(TOUCH, 'dim')), (screen_with(PLAN, 'dim'), self.touch)):
            self.assertEqual(reason(before, after), 'wave_stage_or_dialog_changed')

    def test_a_change_of_the_frame_of_the_screen_stops(self):
        for y, x in ((40, 200), (105, 480), (1100, 100)):   # above the field, the gear key, under the board
            live = self.touch.copy()
            live[y:y + 8, x:x + 8] = 200
            self.assertEqual(reason(self.plan, live), 'wave_stage_or_dialog_changed')

    def test_the_hp_of_the_team(self):
        """The light of a GO mark at 0,0 lies over the first columns of the strip. A digit or a shorter bar is another HP."""
        live = self.touch.copy()
        live[602:620, 54:80] = (40, 220, 220)
        self.assertIsNone(reason(self.plan, live))
        live[602:612, 340:350] = 0
        self.assertEqual(reason(self.plan, live), 'hp_hud_changed')
        self.assertEqual(reason(self.plan, self.touch, (90, 100), (80, 100)), 'hp_reading_changed_without_pixels')

    def test_the_hp_bar_of_the_enemy(self):
        """After a move his bar can be lower. A bar that is higher is another enemy; and between the plan and the touch nothing lowers it."""
        low = self.touch.copy()
        low[turn.enemy.FILL_ROWS, 290:313] = 20
        self.assertIsNone(reason(self.plan, low))
        with self.assertRaisesRegex(turn.Stop, 'preview_enemy_bar_changed: an HP bar of the enemy had 100 percent'):
            turn.preview_bars(self.plan, low, still=True)
        self.assertIn('preview_enemy_bar_changed: an HP bar of the enemy had', reason(low, self.touch))
        hidden = self.touch.copy()
        hidden[443:457, 290:310] = 0   # an effect over a part of the bar
        with self.assertRaisesRegex(turn.Stop, 'preview_enemy_bar_changed'):
            turn.preview_bars(self.plan, hidden)

    def test_the_arena_keeps_its_own_rule(self):
        turn.ARENA = True
        try:
            self.assertFalse(str(reason(self.plan, screen_with(OTHER))).startswith('preview'))
        finally:
            turn.ARENA = False

    def test_the_check_before_the_touch_asks_for_the_same_bar(self):
        """The line of the loop that runs on the capture of the injector."""
        source = (HERE / 'turn.py').read_text(encoding='utf-8')
        self.assertRegex(source, r'same_scene\(frame, live\)\n +if not ARENA and preview_pair\(frame, live\): preview_bars\(frame, live, still=True\)')


@unittest.skipUnless(SHOTS, 'the recordings are not on this machine')
class Recorded(unittest.TestCase):
    """Every recorded move on the free stage."""

    @classmethod
    def setUpClass(cls):
        cls.data = json.loads((FOLDER / 'pairs.json').read_text(encoding='utf-8'))

    def look(self, name):
        path = SHOTS / name
        if not path.is_file():
            self.skipTest(f'{name} is not on this machine')
        return make_preview_scene.picture(SHOTS, name)

    def test_each_recorded_pair_passes(self):
        self.assertGreaterEqual(len(self.data['pairs']), 100)
        self.assertEqual(sum(folder == 'dmg-1218' for folder, _, _ in self.data['pairs']), 13)
        for folder, plan, touch in self.data['pairs']:
            with self.subTest(folder=folder, plan=plan):
                before, after = self.look(f'{folder}/{plan}'), self.look(f'{folder}/{touch}')
                self.assertIsNone(reason(before, after))
                turn.preview_bars(before, after, still=True)

    def test_each_other_enemy_stops(self):
        plans = [f'{folder}/{plan}' for folder, plan, _ in self.data['pairs'][::9]]
        for what, names in self.data['others'].items():
            for name in names:
                after = self.look(name)
                for plan in plans:
                    with self.subTest(what=what, name=name, plan=plan):
                        self.assertIsNotNone(reason(self.look(plan), after))

    def test_a_screen_that_takes_no_move_stops(self):
        before = self.look('/'.join(self.data['pairs'][0][:2]))
        for name, what in self.data['no_move'].items():
            with self.subTest(what=what):
                self.assertEqual(screen.preview_key(self.look(name)), 'dim')
                self.assertIsNotNone(reason(before, self.look(name)))


if __name__ == '__main__':
    unittest.main()
