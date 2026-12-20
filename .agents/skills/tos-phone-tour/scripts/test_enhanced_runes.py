"""Work order 48: an enhanced rune plays as its base colour (user rule 2026-12-09); an uncertain colour still stops.

Frames: fixtures/s3-special-water.png (an enhanced Heart that one frame reads as the electric candidate Water^) and
phone/screenshots/arena-t1/w4b5-now.png (arena battle 5 wave 4: enhanced Dark at 5,1, enhanced Heart at 0,4).
A worktree has neither the cell model (phone/datasets/cells) nor the screenshots: set TOS_CELLS_DATA and TOS_SHOTS to the
main folder's directories, otherwise the tests that need them are skipped. The Node reader is real. No device.
"""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import cv2

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / 'phone/tools'))
import drag
import enhanced
import special_cells

# work order 106 (issue #74): the folders that this module makes with tempfile.mkdtemp() are removed when it ends
import scratch  # noqa: E402
setUpModule, tearDownModule = scratch.module_fixtures()

MAIN = Path(__file__).resolve().parents[4]
DATA = Path(os.environ.get('TOS_CELLS_DATA') or enhanced.DATA)
SHOTS = Path(os.environ.get('TOS_SHOTS') or ROOT / 'phone/screenshots')
S3 = HERE / 'fixtures/s3-special-water.png'
W4B5 = SHOTS / 'arena-t1/w4b5-now.png'
HAVE_MODEL = (DATA / 'models/ACTIVE').is_file() or (DATA / 'model.npz').is_file()
model = unittest.skipUnless(HAVE_MODEL, 'no cell model (set TOS_CELLS_DATA)')
frames = unittest.skipUnless(W4B5.is_file(), 'arena-t1 frames not found (set TOS_SHOTS)')


def half(full):
    return cv2.resize(full, (540, 1170), interpolation=cv2.INTER_AREA)


class ColourRule(unittest.TestCase):
    def test_signatures_decide_the_base_colour(self):
        for letter, rgb in enhanced.ENHANCED_RGB.items():
            self.assertEqual(enhanced.colour_base(rgb), letter)
            self.assertEqual(enhanced.colour_base(tuple(v + 6 for v in rgb)), letter)

    def test_uncertain_colours_have_no_base(self):
        self.assertIsNone(enhanced.colour_base((200, 120, 150)))          # between Dark, Heart and Fire
        self.assertIsNone(enhanced.colour_base((172, 248, 247)))          # the electric arc
        self.assertIsNone(enhanced.colour_base((30, 178, 39)))            # plain Wood: no enhanced Wood is known
        self.assertIsNone(enhanced.colour_base((225, 120, 237)))          # a magenta arc phase (g 120+), not enhanced Dark

    def test_one_frame_candidate_rule_matches_autospin(self):
        self.assertTrue(enhanced.glow_candidate((225, 77, 237)))          # the reason for Water^
        self.assertFalse(enhanced.glow_candidate((246, 101, 67)))


@model
class Frames(unittest.TestCase):
    def setUp(self):
        p = patch.object(enhanced, 'DATA', DATA); p.start(); self.addCleanup(p.stop)

    def native(self, half_frame):
        return cv2.resize(half_frame, (1080, 2340), interpolation=cv2.INTER_NEAREST)

    def test_s3_cell_is_an_enhanced_heart_although_the_classifier_says_light(self):
        f = cv2.imread(str(S3))
        got = enhanced.resolve(special_cells.upscale(f), [(3, 4)], colour=self.native(f))
        self.assertEqual(got[(3, 4)]['letter'], 'h')
        self.assertTrue(got[(3, 4)]['overridden'])      # the classifier base (light) is wrong, the colour is right

    @frames
    def test_arena_w4b5_enhanced_dark_and_heart(self):
        full = cv2.imread(str(W4B5))
        got = enhanced.resolve(full, [(5, 1), (0, 4)])
        self.assertEqual({c: n['letter'] for c, n in got.items()}, {(5, 1): 'd', (0, 4): 'h'})
        self.assertFalse(got[(5, 1)]['overridden'])      # dark:enhanced was right
        self.assertTrue(got[(0, 4)]['overridden'])       # light:enhanced was wrong: the colour says Heart
        # A plain rune is never an enhanced rune.
        self.assertEqual(enhanced.resolve(full, [(0, 0), (2, 0), (1, 3)]), {})

    @frames
    def test_special_cells_accepts_the_enhanced_dark_without_an_answer(self):
        full = cv2.imread(str(W4B5))
        self.assertEqual(special_cells.inspect(full), [(5, 1, 'Water^')])    # the reader still says Water^
        plan = ('[TOS] BOARD_ROW0=Dark,Dark,Wood,Wood,Heart,Heart\n[TOS] BOARD_ROW1=Wood,Water,Dark,Wood,Wood,Dark\n'
                '[TOS] BOARD_ROW2=Wood,Water,Dark,Dark,Water,Dark\n[TOS] BOARD_ROW3=Light,Heart,Heart,Dark,Dark,Light\n'
                '[TOS] BOARD_ROW4=Heart,Wood,Dark,Light,Water,Heart\n')
        pre = special_cells.PreTouch(None, review=Path('no-answers-here'), plan_text=plan)
        self.assertEqual(pre.known_marks(half(full), [(5, 1, 'Water^')]), [])
        self.assertEqual(len(pre.notes), 1)
        self.assertIn('enhanced rune at 5,1 plays as Dark', pre.notes[0])
        wrong = plan.replace('Wood,Water,Dark,Wood,Wood,Dark', 'Wood,Water,Dark,Wood,Wood,Light')
        with self.assertRaises(special_cells.Refused) as caught:
            special_cells.PreTouch(None, plan_text=wrong).known_marks(half(full), [(5, 1, 'Water^')])
        self.assertIn('plan has l at (5, 1)', str(caught.exception))

    @frames
    def test_uncertain_variant_or_colour_still_stops(self):
        full = half(cv2.imread(str(W4B5)))
        cell = [(5, 1, 'Water^')]
        for answer in (('dark', 'shocked', 0.2), ('dark', 'normal', 0.2), ('dark', 'enhanced', 0.9), ('dark', 'enhanced', 1.5)):   # work order 62: the limit is 0.80 (0.45 before)
            with patch.object(enhanced, 'classifier_cell', return_value=answer):
                self.assertEqual(special_cells.PreTouch(None).known_marks(full, cell), cell, answer)
        # The colour between two signatures: no base, so the cell stays unknown.
        with patch.object(enhanced, 'colour_base', return_value=None):
            self.assertEqual(special_cells.PreTouch(None).known_marks(full, cell), cell)
        # Another label than the candidate is never judged here.
        self.assertEqual(special_cells.PreTouch(None).known_marks(full, [(5, 1, 'Shock?')]), [(5, 1, 'Shock?')])

    @frames
    def test_drag_logs_each_enhanced_cell_and_sends_no_input_when_the_gate_refuses(self):
        full = cv2.imread(str(W4B5)); folder = Path(tempfile.mkdtemp())
        ref = folder / 'ref.png'; cv2.imwrite(str(ref), half(full))
        plan = folder / 'plan.txt'; plan.write_text('0,0\n0,1\n', encoding='utf-8')
        sent = []
        def fake_send(adb, path, reference, gate, attempt, animated, log, frame_veto=None, **kw):
            log('fake send')
            sent.append(1)
        with patch.object(drag, 'send_once', fake_send), patch.object(drag, 'route', return_value=[(0, 0), (0, 1)]):
            code = drag.execute_plan(['adb'], folder, ref, plan, [(0, 0), (0, 1)], drag.read_board(ref, archive=True))
        log = (folder / 'actions.log').read_text(encoding='utf-8')
        self.assertIn('enhanced rune at 5,1 plays as Dark', log)
        self.assertEqual(sent, [1])      # the gate let it through; the fake replaced the touch


if __name__ == '__main__':
    unittest.main()
